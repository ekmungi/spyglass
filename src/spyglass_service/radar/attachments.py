"""Files attached to one conversation of an agent: stored under the data folder, read back as text.

Each conversation has a folder of its own, named by the conversation id, below `agent_attachments`.
A file is stored under a generated name; the name the reader gave is kept only as text for display,
cleaned of path parts. Only PDF and plain text are accepted, up to 20 MB and 200 pages, and a file
that is refused leaves nothing behind.
"""

import contextlib
import json
import logging
import re
import threading
import uuid
from pathlib import Path

from spyglass_service.extractors.pdf import extract_pdf

logger = logging.getLogger(__name__)

# The folder below the data folder that holds every conversation's attachments.
FOLDER = "agent_attachments"
# Per conversation: the id, the shown name and the stored name of each of its files.
NAMES_FILE = "names.json"
_COUNTER_FILE = ".next_id"
MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 200
MAX_NAME = 120
# What an extension means: the stored extension and the kind of reading.
_KINDS = {".pdf": ("pdf", ".pdf"), ".txt": ("text", ".txt"), ".md": ("text", ".md"), ".markdown": ("text", ".md")}
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
# Ids are handed out one at a time, so two uploads never share one.
_LOCK = threading.Lock()


class AttachmentError(ValueError):
    """A file cannot be attached or read; the message is a plain sentence for the reader."""


def _root(data_dir: Path) -> Path:
    """The folder that holds every conversation's attachments."""
    return Path(data_dir) / FOLDER


def _thread_dir(data_dir: Path, thread_id: int) -> Path:
    """The folder of one conversation; the id must be a positive whole number."""
    if not isinstance(thread_id, int) or isinstance(thread_id, bool) or thread_id < 1:
        raise AttachmentError("That conversation does not exist.")
    return _root(data_dir) / str(thread_id)


def clean_name(filename: str) -> str:
    """The name to show: no folders, no control characters, no leading dots or spaces, at most 120 letters."""
    base = re.split(r"[\\/]", str(filename))[-1]
    base = _CONTROL.sub("", base).strip(" .")
    if len(base) > MAX_NAME:
        stem, dot, ext = base.rpartition(".")
        base = (stem[: MAX_NAME - len(ext) - 1] + dot + ext) if dot and len(ext) < 10 else base[:MAX_NAME]
    return base or "attachment"


_UNREADABLE_PDF = "This file is not a PDF that can be read."
_PROTECTED_PDF = "This PDF is protected, so it cannot be read."


def _inspect_pdf(data: bytes) -> int:
    """The page count of a readable, unprotected PDF; raises AttachmentError otherwise.

    Any failure of the PDF library, at any step (opening, asking whether it is protected, counting
    the pages, closing), is the plain refusal: a malformed file can break any of them.
    """
    if b"%PDF" not in data[:1024]:
        raise AttachmentError(_UNREADABLE_PDF)
    try:
        import fitz  # PyMuPDF; an optional part of the install
    except ImportError:
        return _inspect_pdf_basic(data)
    doc = None
    try:
        doc = fitz.open(stream=data, filetype="pdf")
        if doc.is_encrypted or doc.needs_pass:
            raise AttachmentError(_PROTECTED_PDF)
        return doc.page_count
    except AttachmentError:
        raise
    except Exception as exc:  # noqa: BLE001 -- a malformed file may break the library anywhere
        raise AttachmentError(_UNREADABLE_PDF) from exc
    finally:
        if doc is not None:
            with contextlib.suppress(Exception):
                doc.close()


def _inspect_pdf_basic(data: bytes) -> int:
    """The same check with pypdf, used when PyMuPDF is not installed."""
    import io

    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise AttachmentError(_PROTECTED_PDF)
        return len(reader.pages)
    except AttachmentError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise AttachmentError(_UNREADABLE_PDF) from exc


def _decode_text(data: bytes) -> str:
    """The text of a plain-text file (UTF-8); raises AttachmentError for anything else."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AttachmentError("This file is not plain text.") from exc
    if "\x00" in text:
        raise AttachmentError("This file is not plain text.")
    return text


def _check(filename: str, data: bytes) -> tuple[str, str, str]:
    """Validate the file; returns (shown name, kind, stored extension) or raises AttachmentError."""
    if not data:
        raise AttachmentError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise AttachmentError(f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB.")
    shown = clean_name(filename)
    kind = _KINDS.get(Path(shown).suffix.lower())
    if kind is None:
        raise AttachmentError("Only PDF and plain text files (.pdf, .txt, .md) can be attached.")
    if kind[0] == "pdf":
        if _inspect_pdf(data) > MAX_PAGES:
            raise AttachmentError(f"This PDF has more than {MAX_PAGES} pages, which is the most that can be attached.")
    else:
        _decode_text(data)
    return shown, kind[0], kind[1]


def _load_names(folder: Path) -> dict:
    """The names record of one conversation; empty when it is missing or unreadable."""
    try:
        loaded = json.loads((folder / NAMES_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _write_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` through a temporary file, so a crash never leaves half a file."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def _next_id(data_dir: Path) -> int:
    """The next free attachment id: one more than any id in use or ever handed out."""
    root = _root(data_dir)
    counter = root / _COUNTER_FILE
    try:
        last = int(counter.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        last = 0
    for folder in root.glob("*/"):
        for key in _load_names(folder):
            with contextlib.suppress(ValueError):
                last = max(last, int(key))
    return last + 1


def save_attachment(data_dir: Path, thread_id: int, filename: str, data: bytes) -> dict:
    """Store one file for a conversation; returns {"id", "filename", "size"}.

    Raises AttachmentError, with a sentence for the reader, for an empty file, one over 20 MB, a kind
    other than PDF or plain text, a PDF that is protected, unreadable or over 200 pages, and text
    that is not UTF-8. A refused file stores nothing.
    """
    folder = _thread_dir(data_dir, thread_id)
    shown, kind, extension = _check(filename, data)
    with _LOCK:
        folder.mkdir(parents=True, exist_ok=True)
        attachment_id = _next_id(data_dir)
        stored = f"{attachment_id}_{uuid.uuid4().hex}{extension}"
        names = _load_names(folder)
        names[str(attachment_id)] = {"filename": shown, "stored": stored, "size": len(data), "kind": kind}
        (folder / stored).write_bytes(data)
        try:
            _write_atomic(folder / NAMES_FILE, json.dumps(names))
            _write_atomic(_root(data_dir) / _COUNTER_FILE, str(attachment_id))
        except OSError:
            (folder / stored).unlink(missing_ok=True)
            raise
    return {"id": attachment_id, "filename": shown, "size": len(data)}


def _find(data_dir: Path, attachment_id: int, thread_id: int) -> tuple[Path, dict]:
    """The folder and record of an attachment of this conversation; raises AttachmentError when there is none.

    Only the conversation's own folder is looked at: an attachment of another conversation is never found.
    """
    folder = _thread_dir(data_dir, thread_id)
    record = _load_names(folder).get(str(attachment_id))
    if isinstance(record, dict) and (folder / str(record.get("stored", ""))).is_file():
        return folder, record
    raise AttachmentError("There is no attachment with that number in this conversation.")


def read_attachment_text(data_dir: Path, attachment_id: int, thread_id: int) -> tuple[str, str]:
    """The text of an attachment of one conversation, and its shown name.

    The conversation must be given and owns the file; there is no search across conversations.
    Raises AttachmentError when there is no such attachment in that conversation or a PDF has no
    text to read (for instance a scan).
    """
    folder, record = _find(data_dir, attachment_id, thread_id)
    data = (folder / record["stored"]).read_bytes()
    text = extract_pdf(data) if record.get("kind") == "pdf" else _decode_text(data)
    if not text.strip():
        raise AttachmentError("This file has no text that can be read; it may be made of scanned images.")
    return text, str(record.get("filename") or "attachment")


def delete_thread_attachments(data_dir: Path, thread_id: int) -> int:
    """Remove every attachment of a conversation; returns how many files were removed."""
    import shutil

    try:
        folder = _thread_dir(data_dir, thread_id)
    except AttachmentError:
        return 0
    if not folder.is_dir():
        return 0
    with _LOCK:
        count = sum(1 for p in folder.iterdir() if p.is_file() and p.name != NAMES_FILE)
        shutil.rmtree(folder, ignore_errors=True)
    return count
