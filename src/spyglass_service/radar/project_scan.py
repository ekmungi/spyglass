"""Read a projects folder by fixed rules: which folders it holds and what each is about.

No AI model takes part. The scan lists the names directly inside the chosen folder and directly
inside each of its folders, and goes no deeper. The only file it ever opens is a folder's project
note: the note named like the folder ("Garden/Garden.md") or, without one, a note named README,
index, about, overview or project. From it the scan takes a suggested description: a property
named description, summary or about, or else the first paragraph. Three signs, checked in a
fixed order, say whether the folder holds several projects, is one project, or cannot be told
(`Scan.holds`).
"""

import logging
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

import yaml

from spyglass_service.radar.text_clean import clean_line

logger = logging.getLogger(__name__)

# The longest description of a project, typed or taken from a note.
DESCRIPTION_MAX = 600
# Most folders one scan lists; the signs still count every folder.
MAX_LISTED = 200
# How much of a note is read for its first paragraph.
NOTE_BYTES = 64 * 1024
# The ending of a note file.
NOTE_ENDING = ".md"
# What a project note may be called when no note is named like its folder, in this order.
NOTE_NAMES = ("readme", "index", "_index", "about", "overview", "project")
# The properties of a note that hold a description, in this order.
DESCRIPTION_KEYS = ("description", "summary", "about")
# Most folder names one listing returns for the Profile tab (names only, nothing is opened).
MAX_FOLDER_NAMES = 5_000
# Most names of each kind handed to the AI check.
MAX_NAMES = 100
# Windows marks a file that the cloud service keeps online only; opening it would download it.
_ONLINE_ONLY = 0x00400000 | 0x00040000

SEVERAL, ONE, UNCLEAR = "several", "one", "unclear"

# The start of a line that is not plain text: a heading, a picture or embed, a quote, a table, code,
# a comment, a rule, or a list item.
_NOT_TEXT = re.compile(r"^(#|!\[|>|\||```|~~~|<|%%|---|\*\*\*|___|===|[-*+] |\d+[.)] )")
_WIKI_LINK = re.compile(r"\[\[([^\]|]*\|)?([^\]]*)\]\]")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_MARKS = re.compile(r"[*_`~]+")


class ScanError(ValueError):
    """The folder cannot be read; the message is a plain sentence for the reader."""


@dataclass(frozen=True)
class Candidate:
    """One folder as a possible project."""

    name: str
    # The first paragraph of the folder's own note, or "".
    description: str
    # The number of files directly inside the folder.
    files: int
    # Whether the folder holds a note named like itself (a saved note can then link to it).
    has_note: bool
    # The file name of the folder's project note, or None when it has none.
    note: str | None = None


@dataclass(frozen=True)
class Scan:
    """What a scan found in one folder."""

    folder: str
    # "several", "one" or "unclear".
    holds: str
    # One sentence saying which sign decided.
    reason: str
    # The chosen folder itself, as one project.
    own: Candidate
    # The folders directly inside it, by name, at most MAX_LISTED.
    folders: tuple[Candidate, ...]
    # True when the folder holds more folders than are listed.
    truncated: bool


def first_paragraph(text: str) -> str:
    """The first paragraph of plain text of a note, as one line of at most DESCRIPTION_MAX.

    The properties block at the top and every block that starts as a heading, picture, quote,
    table, code, comment or list item are skipped; link marks and emphasis marks are removed.
    Returns "" when there is no such paragraph.
    """
    lines = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and lines[0].strip() == "---":
        try:
            end = next(i for i in range(1, len(lines)) if lines[i].strip() in ("---", "..."))
        except StopIteration:
            return ""  # A properties block that never closes: nothing below it is plain text.
        lines = lines[end + 1:]
    block: list[str] = []
    in_code = False
    for raw in lines:
        line = raw.strip()
        if line.startswith(("```", "~~~")):
            in_code = not in_code
            if block:
                break
            continue
        if in_code:
            continue
        if not line:
            if block:
                break
            continue
        if not block and _NOT_TEXT.match(line):
            continue
        if block and _NOT_TEXT.match(line):
            break
        block.append(line)
    # Cut before the patterns run: on a long run of brackets they would take seconds.
    plain = _WIKI_LINK.sub(lambda m: m.group(2), " ".join(block)[: 4 * DESCRIPTION_MAX])
    plain = _MARKS.sub("", _LINK.sub(lambda m: m.group(1), plain))
    return clean_line(plain, DESCRIPTION_MAX)


def _is_link(path: Path) -> bool:
    """True for a symbolic link or a junction: its target may lie outside the chosen folder."""
    try:
        return path.is_symlink() or path.is_junction()
    except OSError:
        return True


def _plain_name(name: str) -> bool:
    """False for a name that cannot be written as UTF-8 (a broken character pair on disk)."""
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _entries(folder: Path) -> tuple[list[Path], list[Path]]:
    """The visible folders and files directly inside `folder`, each sorted by name.

    Names that start with a dot, names that are not valid text and links are left out. An entry
    that cannot be read is skipped.
    Raises OSError when the folder itself cannot be listed.
    """
    folders: list[Path] = []
    files: list[Path] = []
    for entry in folder.iterdir():
        if entry.name.startswith(".") or not _plain_name(entry.name) or _is_link(entry):
            continue
        try:
            (folders if entry.is_dir() else files).append(entry)
        except OSError:
            logger.warning("an entry of a projects folder could not be read")
    by_name = lambda p: p.name.casefold()  # noqa: E731 -- a sort key used twice on the next line
    return sorted(folders, key=by_name), sorted(files, key=by_name)


def _project_note(folder: Path, files: list[Path]) -> tuple[Path | None, bool]:
    """The folder's project note and whether it is named like the folder; (None, False) without one.

    The note named like the folder wins; otherwise the first of NOTE_NAMES that exists.
    """
    by_name = {f.name.casefold(): f for f in files}
    own = by_name.get((folder.name + NOTE_ENDING).casefold())
    if own is not None:
        return own, True
    for name in NOTE_NAMES:
        found = by_name.get(name + NOTE_ENDING)
        if found is not None:
            return found, False
    return None, False


def _properties(text: str) -> dict:
    """The properties block at the top of a note as a dict; {} when there is none or it is not valid."""
    lines = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return {}
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() in ("---", "..."))
        data = yaml.safe_load("\n".join(lines[1:end]))
    except Exception:  # noqa: BLE001 -- a note is outside text: an invalid date or number in it means "no properties"
        return {}
    return {str(k).casefold(): v for k, v in data.items()} if isinstance(data, dict) else {}


def note_description(text: str) -> str:
    """The description a project note gives: a description property, or else its first paragraph."""
    properties = _properties(text)
    for key in DESCRIPTION_KEYS:
        value = properties.get(key)
        if isinstance(value, str) and value.strip():
            return clean_line(value, DESCRIPTION_MAX)
    return first_paragraph(text)


def _note_text(note: Path) -> str:
    """The start of a note as text; "" when it is online only, unreadable or not text."""
    try:
        attributes = getattr(os.stat(note), "st_file_attributes", 0)
        if attributes & _ONLINE_ONLY or not stat.S_ISREG(os.stat(note).st_mode):
            return ""
        with open(note, "rb") as handle:
            raw = handle.read(NOTE_BYTES)
    except OSError:
        logger.warning("a project note could not be read")
        return ""
    if b"\x00" in raw:
        return ""
    return raw.decode("utf-8", errors="replace")


def _candidate(folder: Path, files: list[Path] | None = None) -> Candidate:
    """`folder` as a possible project; an unreadable folder has no files and no note."""
    if files is None:
        try:
            files = _entries(folder)[1]
        except OSError:
            logger.warning("a folder inside the projects folder could not be listed")
            files = []
    note, own = _project_note(folder, files)
    description = note_description(_note_text(note)) if note else ""
    return Candidate(name=folder.name, description=description, files=len(files),
                     has_note=own, note=note.name if note else None)


def _has_project_note(folder: Path) -> bool:
    """Whether a folder holds a project note; nothing is opened. An unreadable folder has none."""
    try:
        return _project_note(folder, _entries(folder)[1])[0] is not None
    except OSError:
        return False


def checked_folder(text: object) -> Path:
    """The path as an existing folder, or ScanError with a plain sentence."""
    value = str(text or "").strip()
    if not value:
        raise ScanError("Choose a folder first.")
    path = Path(value)
    if not path.is_absolute():
        raise ScanError("Give the full path of the folder, starting with the drive.")
    try:
        if not path.exists():
            raise ScanError("Spyglass cannot find this folder.")
        if not path.is_dir():
            raise ScanError("This is a file, not a folder.")
    except OSError:
        raise ScanError("Spyglass cannot find this folder.") from None
    return path


def _verdict(own: Candidate, total: int, with_note: int, empty: bool) -> tuple[str, str]:
    """Which of the three signs decides, as (holds, reason)."""
    if total and with_note * 2 > total:
        return SEVERAL, f"{with_note} of the {total} folders inside hold their own project note."
    if own.note:
        return ONE, f"This folder holds its own project note, {own.note}."
    if empty:
        return UNCLEAR, "This folder is empty."
    if not total:
        return ONE, "This folder holds no folders."
    if with_note:
        return UNCLEAR, f"Only {with_note} of the {total} folders inside hold their own project note."
    count = "The one folder inside does not hold" if total == 1 else f"None of the {total} folders inside holds"
    return UNCLEAR, f"{count} its own project note."


def scan_folder(folder: object) -> Scan:
    """Read `folder` one level deep and say what it holds.

    Raises ScanError with a plain sentence when the path is empty, not absolute, missing, not a
    folder or cannot be listed.
    """
    root = checked_folder(folder)
    try:
        folders, files = _entries(root)
    except OSError:
        raise ScanError("Spyglass cannot read this folder.") from None
    own = _candidate(root, files)
    # A note is opened only for the folders that are listed; the signs still count every folder.
    candidates = [_candidate(sub) for sub in folders[:MAX_LISTED]]
    with_note = (sum(1 for c in candidates if c.note)
                 + sum(1 for sub in folders[MAX_LISTED:] if _has_project_note(sub)))
    holds, reason = _verdict(own, len(folders), with_note, empty=not folders and not files)
    return Scan(folder=str(root), holds=holds, reason=reason, own=own,
                folders=tuple(candidates), truncated=len(folders) > MAX_LISTED)


def folder_names(folder: object) -> list[str]:
    """The names of the visible folders directly inside a folder, at most MAX_FOLDER_NAMES.

    Raises ScanError like `scan_folder`. Nothing is opened.
    """
    root = checked_folder(folder)
    try:
        return [p.name for p in _entries(root)[0][:MAX_FOLDER_NAMES]]
    except OSError:
        raise ScanError("Spyglass cannot read this folder.") from None


def names_inside(folder: object) -> dict:
    """The names directly inside a folder, for the AI check: {"name", "folders", "files"}.

    Only names are returned, at most MAX_NAMES of each kind, and never the path above the folder.
    Raises ScanError like `scan_folder`.
    """
    root = checked_folder(folder)
    try:
        folders, files = _entries(root)
    except OSError:
        raise ScanError("Spyglass cannot read this folder.") from None
    return {"name": root.name, "folders": [p.name for p in folders[:MAX_NAMES]],
            "files": [p.name for p in files[:MAX_NAMES]]}
