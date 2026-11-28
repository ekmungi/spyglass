"""Saved notes: Spyglass writes a story as one new note file into the folder the reader chose.

The folder is stored in one document (RadarDoc key "saved_notes": {"folder": str | None}). It is
the only folder Spyglass writes notes into. A note is always a new file directly inside it: the
file is created by a call that fails when the name exists, so nothing is ever changed, replaced
or deleted. The service builds the file's name and its text itself; a request names only the
story and, when the reader chose one, a kept project. Nothing is sent to an AI model.
A story's title, summary, reason and key points come from the web or from an AI model, and a notes
program renders the file, so that text is written as plain words (`plain_words`): it cannot form a
link, an embedded picture or note, a tag, a code block or HTML. The reader's own note is theirs
and is written as they typed it.
After a save the story's ItemExtra data holds "note": {"name", "project", "at"}.
"""

import json
import logging
import re
from datetime import date, datetime
from pathlib import Path

from sqlmodel import Session, select

from spyglass_service.radar import projects
from spyglass_service.radar.models import ItemExtra, ItemState, RadarDoc, Signal, dumps, loads, utcnow
from spyglass_service.radar.serialize import radar_items
from spyglass_service.radar.text_clean import clean_line, clean_text

logger = logging.getLogger(__name__)

DOC_KEY = "saved_notes"
# The longest path of the folder for saved notes.
FOLDER_MAX = 1024
# The longest title part of a file name.
TITLE_MAX = 80
# The longest whole path of a note; Windows refuses paths much beyond this.
PATH_MAX = 240
# How many numbered names are tried when a name is taken.
MAX_COPIES = 50
# The longest reader's note and summary written into a file.
TEXT_MAX = 20_000
UNTITLED = "Untitled"
# Characters Windows does not allow in a file name, and control characters.
_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# Names Windows keeps for devices; a file must not be called like one.
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
# Characters that would break a wiki link.
_LINK_BREAKERS = set("[]|#^")
# Characters that start markup in a notes program wherever they stand: a backslash escape, code,
# HTML, a link or an embed, a tag or a heading, a table, a code fence or strike-through, and math.
_MARKUP = re.compile(r"([\\`<\[\]#|~$])")
# What a notes program turns into a link as it stands: the start of an address ("https:", "mailto:",
# "obsidian:"), "www." and the "@" of a mail address.
_ADDRESS = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]{1,20}:(?=//)|\bmailto:|\bwww\.|@")
# A percent sign that is followed by another one.
_COMMENT = re.compile(r"%(?=%)")
# A quote or a call-out starts with ">" at the beginning of a line.
_LINE_QUOTE = re.compile(r"^(\s*)>", re.MULTILINE)


class NoteError(ValueError):
    """A note cannot be saved; `status` is the HTTP status and the message a plain sentence."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


def get_folder(session: Session) -> str | None:
    """The folder for saved notes, or None when the reader has not chosen one."""
    row = session.get(RadarDoc, DOC_KEY)
    raw = loads(row.body if row else None, {})
    folder = raw.get("folder") if isinstance(raw, dict) else None
    return folder if isinstance(folder, str) and folder.strip() else None


def folder_state(session: Session) -> dict:
    """{"folder", "found"}: the stored folder and whether it is a folder that exists now."""
    folder = get_folder(session)
    try:
        found = bool(folder) and Path(folder).is_dir()
    except OSError:
        found = False
    return {"folder": folder, "found": found}


def set_folder(session: Session, folder: object) -> dict:
    """Store the folder for saved notes and return `folder_state`. An empty value forgets it.

    Raises NoteError (422) with a plain sentence when the path is not the full path of an
    existing folder.
    """
    value = str(folder or "").strip()
    if value:
        if len(value) > FOLDER_MAX:
            raise NoteError("This path is too long.", 422)
        path = Path(value)
        if not path.is_absolute():
            raise NoteError("Give the full path of the folder, starting with the drive.", 422)
        try:
            exists, is_dir = path.exists(), path.is_dir()
        except OSError:
            exists, is_dir = False, False
        if not exists:
            raise NoteError("Spyglass cannot find this folder.", 422)
        if not is_dir:
            raise NoteError("This is a file, not a folder.", 422)
        value = str(path)
    row = session.get(RadarDoc, DOC_KEY) or RadarDoc(key=DOC_KEY, body="{}")
    row.body = dumps({"folder": value or None})
    row.updated_at = utcnow()
    session.add(row)
    session.commit()
    return folder_state(session)


def title_part(title: object, room: int = TITLE_MAX) -> str:
    """A story's title as the title part of a file name: at most `room` characters, never empty.

    Characters Windows forbids are removed, spaces and dots at the end go, and a name Windows
    keeps for a device gets an underscore.
    """
    text = clean_line(_FORBIDDEN.sub(" ", str(title or "")), 10_000)
    text = text[: max(room, 1)].strip(" .")
    if not text:
        return UNTITLED[: max(room, 1)]
    return f"{text}_" if text.split(".")[0].casefold() in _RESERVED else text


def note_name(folder: Path, title: object, day: date, copy: int = 1) -> str:
    """The file name for a note: the day, the title and ".md", numbered from the second copy on.

    The title is shortened further when the whole path would pass PATH_MAX characters.
    """
    suffix = "" if copy <= 1 else f" ({copy})"
    fixed = len(str(folder)) + 1 + len(day.isoformat()) + 1 + len(suffix) + len(".md")
    return f"{day.isoformat()} {title_part(title, min(TITLE_MAX, PATH_MAX - fixed))}{suffix}.md"


def plain_words(text: str) -> str:
    """Outside text with every character that starts markup escaped, so it shows as plain words.

    A notes program then renders the text as it reads: no link, embed, tag, heading, table, code
    block, HTML, comment or math can come out of it.
    """
    escaped = _MARKUP.sub(r"\\\1", text)
    escaped = _LINE_QUOTE.sub(r"\1\\>", escaped)
    # A web address, a mail address or "www." would be turned into a link as it stands.
    escaped = _ADDRESS.sub(lambda m: m.group(0).replace(":", "\\:").replace(".", "\\.").replace("@", "\\@"), escaped)
    # Two percent signs open a hidden comment: no two may stand side by side.
    return _COMMENT.sub("%\\\\", escaped)


def _quoted(value: object) -> str:
    """A value for the properties block: one line in double quotes, safe for any text."""
    return json.dumps(clean_line(value, 2_000), ensure_ascii=False)


def _web_address(url: object) -> str | None:
    """The address when it is an ordinary web address, else None (it is then left out)."""
    text = clean_line(url, 2_000)
    return text if text.lower().startswith(("http://", "https://")) and " " not in text else None


def project_text(project: dict | None) -> str | None:
    """How a kept project is written in a note: a wiki link when it has its own note, else its name."""
    if project is None:
        return None
    name = clean_line(project["name"], projects.NAME_MAX)
    linkable = project.get("from_folder") and project.get("has_note") and not (_LINK_BREAKERS & set(name))
    return f"[[{name}]]" if linkable else name


def note_text(item: dict, *, user_note: str | None, project: dict | None, day: date) -> str:
    """The whole text of a note for a serialized story (see `radar.serialize.radar_items`)."""
    title = clean_line(item.get("title") or item.get("headline"), 300) or UNTITLED
    address = _web_address(item.get("url"))
    shown = project_text(project)
    published = str(item.get("published_at") or "")[:10]
    head = ["---", f"title: {_quoted(title)}"]
    if address:
        head.append(f"source: {_quoted(address)}")
    head.append(f"saved: {day.isoformat()}")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", published):
        head.append(f"published: {published}")
    if shown:
        head.append(f"project: {_quoted(shown)}")
    head.append("---")
    parts = ["\n".join(head), f"# {plain_words(title)}"]
    if shown:
        # A link is written as it is; a plain name is the name of a folder and is written as plain words.
        parts.append(f"Related project: {shown if shown.startswith('[[') else plain_words(shown)}.")
    what = plain_words(clean_text(item.get("what"), TEXT_MAX))
    if what:
        parts.append(f"## Summary\n\n{what}")
    why = plain_words(clean_text(item.get("why"), TEXT_MAX))
    if why:
        parts.append(f"## Why it matters\n\n{why}")
    points = [plain_words(clean_line(p, 1_000)) for p in item.get("key_points") or [] if isinstance(p, str)]
    if any(points):
        parts.append("## Key points\n\n" + "\n".join(f"- {p}" for p in points if p))
    mine = clean_text(user_note, TEXT_MAX)
    if mine:
        parts.append(f"## Your note\n\n{mine}")
    if address:
        safe = address.replace("(", "%28").replace(")", "%29").replace("<", "%3C").replace(">", "%3E")
        parts.append(f"[Read the story]({safe})")
    return "\n\n".join(parts) + "\n"


def _kept_project(session: Session, name: object) -> dict | None:
    """The kept project of that name, None for no name, or NoteError for an unknown one."""
    wanted = clean_line(name, projects.NAME_MAX)
    if not wanted:
        return None
    for entry in projects.project_directory(session):
        if entry["name"].casefold() == wanted.casefold():
            return entry
    raise NoteError(f'"{wanted}" is not one of your projects.', 422)


def _story(session: Session, item_id: int) -> tuple[dict, str | None]:
    """The serialized story and the reader's own note on it, or NoteError (404)."""
    rows = radar_items(session, [item_id])
    if not rows:
        raise NoteError("Spyglass has no such story.", 404)
    state = session.exec(select(ItemState).where(ItemState.item_id == item_id)).first()
    return rows[0], state.user_note if state else None


def _free_name(folder: Path, title: object, day: date) -> str:
    """The first name for a note that no file in the folder has yet (the save itself decides for good)."""
    for copy in range(1, MAX_COPIES + 1):
        name = note_name(folder, title, day, copy)
        try:
            if not (folder / name).exists():
                return name
        except OSError:
            return name
    return note_name(folder, title, day, MAX_COPIES)


def preview(session: Session, item_id: int, today: date | None = None) -> dict:
    """What "Save note" would do for a story, without writing anything.

    Returns {"folder", "found", "name", "project_hint", "saved"}: the name the file would get
    (None without a usable folder), the kept project the reader's own note names (or None), and
    the last note saved for this story ({"name", "project", "at"} or None).
    """
    item, user_note = _story(session, item_id)
    state = folder_state(session)
    names = [p["name"] for p in projects.project_directory(session)]
    extra = session.exec(select(ItemExtra).where(ItemExtra.item_id == item_id)).first()
    data = loads(extra.data, {}) if extra else {}
    saved = data.get("note") if isinstance(data, dict) and isinstance(data.get("note"), dict) else None
    name = _free_name(Path(state["folder"]), item.get("title"), today or datetime.now().date()) if state["found"] else None
    return {**state, "name": name, "project_hint": projects.project_from_note(user_note, names), "saved": saved}


def save_note(session: Session, item_id: int, project: object = None, today: date | None = None) -> dict:
    """Write the note for a story and return {"name", "path", "project"}.

    Raises NoteError with a plain sentence: 409 when no folder is chosen, the folder is gone or
    the file cannot be written, 404 for an unknown story, 422 for a project that is not kept.
    """
    item, user_note = _story(session, item_id)
    kept = _kept_project(session, project)
    state = folder_state(session)
    if not state["folder"]:
        raise NoteError("Choose a folder for saved notes in Settings first.")
    if not state["found"]:
        raise NoteError("Spyglass cannot find the folder for saved notes. Choose it again in Settings.")
    folder = Path(state["folder"])
    day = today or datetime.now().date()
    data = note_text(item, user_note=user_note, project=kept, day=day).encode("utf-8")
    for copy in range(1, MAX_COPIES + 1):
        target = folder / note_name(folder, item.get("title"), day, copy)
        try:
            # "x" fails when the file exists, so a note is never written over another file.
            handle = open(target, "xb")  # noqa: SIM115 -- closed below; a failed write must remove the file
        except FileExistsError:
            continue
        except OSError:
            logger.warning("a note could not be created in the folder for saved notes")
            raise NoteError("Spyglass could not write the note into the folder for saved notes.") from None
        try:
            with handle:
                handle.write(data)
        except OSError:
            # Only the file this call created a moment ago is removed, so no half-written note stays.
            logger.warning("a note could not be written into the folder for saved notes")
            try:
                target.unlink()
            except OSError:
                logger.warning("a half-written note could not be removed")
            raise NoteError("Spyglass could not write the note into the folder for saved notes.") from None
        return _remember(session, item_id, target, kept)
    raise NoteError("There are already many notes with this name. Rename or move some of them first.")


def _remember(session: Session, item_id: int, target: Path, kept: dict | None) -> dict:
    """Record on the story that a note was saved, and return what the reader is told."""
    entry = {"name": target.name, "project": kept["name"] if kept else None, "at": utcnow().isoformat()}
    row = session.exec(select(ItemExtra).where(ItemExtra.item_id == item_id)).first()
    data = loads(row.data, {}) if row else {}
    merged = {**(data if isinstance(data, dict) else {}), "note": entry}
    if row is None:
        row = ItemExtra(item_id=item_id, data=dumps(merged))
    row.data = dumps(merged)
    session.add(row)
    session.add(Signal(item_id=item_id, kind="vault", value="note"))
    session.commit()
    return {"name": target.name, "path": str(target), "project": entry["project"]}
