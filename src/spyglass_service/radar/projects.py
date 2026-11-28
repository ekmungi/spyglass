"""The reader's projects: which ones are kept, and what each one is about.

One document (RadarDoc key "projects", JSON in `body`) holds everything:
  {"folder": str | None,            the projects folder the reader chose, if any
   "holds": "several" | "one" | None,   what that folder holds, as the reader confirmed it
   "projects": [{"name", "description", "from_folder", "has_note"}],   the kept projects
   "ignored": [str]}                folders of the projects folder the reader left unticked
A project is kept because the reader ticked it on the review screen or typed it by hand. Only kept
projects are ever offered to an AI model (`described_projects`), by name and description. An
earlier version stored a bare list of described projects; it is read as kept projects typed by hand.
Reading the folder itself is `project_scan`; merging a scan with this document is `project_review`.
"""

import logging
import re
from pathlib import Path

from sqlmodel import Session

from spyglass_service.radar.models import RadarDoc, dumps, loads, utcnow
from spyglass_service.radar.project_scan import DESCRIPTION_MAX, ONE, SEVERAL
from spyglass_service.radar.text_clean import clean_line

logger = logging.getLogger(__name__)

DOC_KEY = "projects"
NAME_MAX = 80
# Most projects the reader can keep; the list goes into prompts, so it stays short.
MAX_ENTRIES = 100
# Most folder names remembered as left unticked.
MAX_IGNORED = 200
# The longest path of a projects folder.
FOLDER_MAX = 1024
# Names this short ("AI", "UX") match a note only with their exact case.
SHORT_NAME = 3


def name_key(name: object) -> str:
    """The key two names are compared by: the name as it would be stored, without regard to case.

    A folder named with two spaces in a row is stored with one, so both must give the same key.
    """
    return clean_line(name, NAME_MAX + 1).casefold()


def _entry(raw: object) -> dict | None:
    """A stored project as a clean dict, or None when it has no usable name."""
    if not isinstance(raw, dict) or not isinstance(raw.get("name"), str) or not raw["name"].strip():
        return None
    return {"name": raw["name"], "description": str(raw.get("description") or ""),
            "from_folder": raw.get("from_folder") is True, "has_note": raw.get("has_note") is True}


def load(session: Session) -> dict:
    """The stored document in its current shape; an empty one when none is stored or it is corrupt."""
    row = session.get(RadarDoc, DOC_KEY)
    raw = loads(row.body if row else None, None)
    if isinstance(raw, list):  # the earlier shape: described projects only
        raw = {"projects": raw}
    if not isinstance(raw, dict):
        raw = {}
    entries = raw.get("projects") if isinstance(raw.get("projects"), list) else []
    folder = raw.get("folder") if isinstance(raw.get("folder"), str) and raw["folder"].strip() else None
    ignored = raw.get("ignored") if isinstance(raw.get("ignored"), list) else []
    return {"folder": folder,
            "holds": raw.get("holds") if folder and raw.get("holds") in (SEVERAL, ONE) else None,
            "projects": [e for e in map(_entry, entries) if e],
            "ignored": [n for n in ignored if isinstance(n, str) and n] if folder else []}


def _store(session: Session, doc: dict) -> None:
    """Write the document."""
    row = session.get(RadarDoc, DOC_KEY) or RadarDoc(key=DOC_KEY, body="{}")
    row.body = dumps(doc)
    row.updated_at = utcnow()
    session.add(row)
    session.commit()


def cleaned_projects(entries: object) -> list[dict]:
    """Entries as clean projects, or ValueError naming the first problem.

    Names (at most 80 characters) and descriptions (at most 600) are cleaned to one plain line.
    More than 100 entries, a missing or repeated name (whatever its case) or text over its limit
    is refused.
    """
    if not isinstance(entries, list):
        raise ValueError("The projects must be a list.")
    if len(entries) > MAX_ENTRIES:
        raise ValueError(f"At most {MAX_ENTRIES} projects can be kept.")
    out: list[dict] = []
    names: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise ValueError("Each project needs a name.")
        name = clean_line(entry["name"], NAME_MAX + 1)
        description = clean_line(entry.get("description") or "", DESCRIPTION_MAX + 1)
        if not name:
            raise ValueError("Each project needs a name.")
        if len(name) > NAME_MAX:
            raise ValueError(f"The project name {clean_line(name, 40)} is longer than {NAME_MAX} characters.")
        if len(description) > DESCRIPTION_MAX:
            raise ValueError(f"A description can be at most {DESCRIPTION_MAX} characters.")
        if name.casefold() in names:
            raise ValueError(f"The project {name} is listed twice.")
        names.add(name.casefold())
        out.append({"name": name, "description": description,
                    "from_folder": entry.get("from_folder") is True,
                    "has_note": entry.get("has_note") is True})
    return out


def save_project_directory(session: Session, entries: list[dict], *,
                           clear_folder: bool = False) -> list[dict]:
    """Replace the kept projects with the list the reader edited, and return what was stored.

    Whether a project came from the folder is taken from the stored document, never from the
    request, so a new name is always a project typed by hand. A project from the folder that the
    reader took off the list is remembered as ignored. `clear_folder` forgets the projects folder:
    every project then counts as typed by hand. Raises ValueError, storing nothing, for a list
    `cleaned_projects` refuses.
    """
    cleaned = cleaned_projects(entries)
    doc = load(session)
    stored = {p["name"].casefold(): p for p in doc["projects"]}
    kept: list[dict] = []
    for entry in cleaned:
        before = stored.get(entry["name"].casefold())
        from_folder = bool(before and before["from_folder"]) and not clear_folder
        kept.append({**entry, "from_folder": from_folder,
                     "has_note": bool(before and before["has_note"]) and from_folder})
    names = {p["name"].casefold() for p in kept}
    removed = [p["name"] for p in doc["projects"] if p["from_folder"] and p["name"].casefold() not in names]
    if clear_folder:
        doc = {"folder": None, "holds": None, "projects": kept, "ignored": []}
    else:
        ignored = [n for n in doc["ignored"] if n.casefold() not in names]
        if doc["holds"] == SEVERAL:
            ignored += [n for n in removed if n.casefold() not in {i.casefold() for i in ignored}]
        # When the list is full, the names ignored longest ago make room for the newest.
        doc = {**doc, "projects": kept, "ignored": ignored[-MAX_IGNORED:]}
    _store(session, doc)
    return kept


def store_review(session: Session, *, folder: str, holds: str, kept: list[dict],
                 ignored: list[str], listed: set[str] | None = None) -> None:
    """Store what the reader kept on the review screen.

    `kept` are the ticked rows ({"name", "description", "has_note"}) and `ignored` the names of
    the unticked ones. Projects typed by hand stay unless a kept row has their name, which then
    becomes a project from the folder. In the same folder a project from the folder that is not
    kept leaves the list; projects from another, earlier folder stay and count as typed by hand.
    `listed` holds the keys of the folders the review showed when the folder has more than it
    lists; a project from the folder that was not shown then stays as it is.
    Raises ValueError, storing nothing, when the result is not a valid list.
    """
    if holds not in (SEVERAL, ONE):
        raise ValueError("Say whether the folder holds several projects or is one project.")
    doc = load(session)
    same_folder = same_path(doc["folder"], folder)
    rows = [{**row, "from_folder": True} for row in kept]
    names = {name_key(r.get("name", "")) for r in rows}
    stay: list[dict] = []
    for project in doc["projects"]:
        key = name_key(project["name"])
        if key in names:
            continue
        if same_folder and project["from_folder"]:
            # Shown and not kept: it leaves. Not shown, because the list was cut: it stays.
            if holds == SEVERAL and listed is not None and key not in listed:
                stay.append(project)
            continue
        stay.append({**project, "from_folder": False, "has_note": False})
    projects = cleaned_projects(stay + rows)
    left_out = [clean_line(n, NAME_MAX) for n in ignored if isinstance(n, str)]
    _store(session, {"folder": folder, "holds": holds, "projects": projects,
                     "ignored": [n for n in left_out if n and name_key(n) not in names][-MAX_IGNORED:]
                     if holds == SEVERAL else []})


def same_path(a: str | None, b: str | None) -> bool:
    """Whether two folder paths name the same folder (case and a closing slash aside)."""
    if not a or not b:
        return False
    norm = lambda p: str(Path(p)).rstrip("\\/").casefold()  # noqa: E731 -- used twice on the next line
    return norm(a) == norm(b)


def project_directory(session: Session, settings: object = None) -> list[dict]:
    """The kept projects, each {"name", "description", "from_folder", "has_note", "in_vault"}.

    `settings` is not used any more; callers that still pass it keep working. "in_vault" is true
    for every kept project: it is what the project pickers of the interface list.
    """
    return [{**p, "in_vault": True} for p in load(session)["projects"]]


def described_projects(session: Session) -> list[dict]:
    """The kept projects as [{"name", "description"}]; a description may be empty.

    This is the only list of projects an AI model may be shown.
    """
    return [{"name": p["name"], "description": p["description"]} for p in load(session)["projects"]]


def project_from_note(note: str | None, names: list[str]) -> str | None:
    """The project a note names (whole word, any case; short names need their exact case).

    When several names match, the longest wins, so "Beta Project" beats "Beta".
    """
    if not note:
        return None
    for name in sorted({n for n in names if n and n.strip()}, key=len, reverse=True):
        flags = 0 if len(name) <= SHORT_NAME else re.IGNORECASE
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", note, flags):
            return name
    return None
