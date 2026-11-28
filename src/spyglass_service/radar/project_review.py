"""The review screen's data: a scan of the projects folder merged with what the reader kept before.

`review` turns a scan into the rows the reader ticks; `overview` is what the Profile tab shows
about the stored folder without opening the review. Neither writes anything. A folder's name and
a stored project's name are compared through `projects.name_key`, because a stored name is the
folder's name cleaned to one plain line.
"""

import logging

from sqlmodel import Session

from spyglass_service.radar import project_scan, projects
from spyglass_service.radar.project_scan import ONE, SEVERAL, Candidate, Scan, ScanError
from spyglass_service.radar.projects import NAME_MAX, name_key
from spyglass_service.radar.text_clean import clean_line

logger = logging.getLogger(__name__)


def _keepable(name: str) -> bool:
    """Whether a folder's name fits a project's name; a longer one cannot be kept."""
    return 0 < len(clean_line(name, NAME_MAX + 1)) <= NAME_MAX


def _row(candidate: Candidate, stored: dict | None, *, ticked: bool, new: bool) -> dict:
    """One row of the review screen.

    A stored description wins over the note's text, because the reader may have reworded it;
    "from_note" says that the text shown is the note's. A folder whose name is too long for a
    project arrives unticked.
    """
    kept_text = stored["description"] if stored and stored["description"] else ""
    return {"name": candidate.name, "description": kept_text or candidate.description,
            "files": candidate.files, "has_note": candidate.has_note, "note": candidate.note,
            "from_note": bool(candidate.description) and not kept_text,
            "ticked": ticked and _keepable(candidate.name), "new": new}


def review(session: Session, scan: Scan) -> dict:
    """The review screen for a scan: the conclusion, its reason and the rows for both answers.

    Returns {"folder", "name", "holds", "reason", "first_time", "several": [row], "one": row,
    "truncated"}. The first time a folder is read every folder arrives ticked. Later the reader's
    choices are kept: kept projects are ticked, ignored folders are not, and a folder that is
    neither is unticked and marked new. A folder named like a project typed by hand arrives ticked.
    """
    doc = projects.load(session)
    first_time = not projects.same_path(doc["folder"], scan.folder)
    kept = {name_key(p["name"]): p for p in doc["projects"]}
    ignored = {name_key(n) for n in doc["ignored"]}
    rows = []
    for candidate in scan.folders:
        key = name_key(candidate.name)
        stored = kept.get(key)
        known = stored is not None or key in ignored
        rows.append(_row(candidate, stored, ticked=first_time or stored is not None,
                         new=not first_time and not known))
    own = _row(scan.own, kept.get(name_key(scan.own.name)), ticked=True, new=False)
    # The reader's earlier answer for this folder stands until they change it on the screen.
    holds = doc["holds"] if not first_time and doc["holds"] else scan.holds
    return {"folder": scan.folder, "name": scan.own.name, "holds": holds, "reason": scan.reason,
            "first_time": first_time, "several": rows, "one": own, "truncated": scan.truncated}


def overview(session: Session) -> dict:
    """What the Profile tab shows: the folder, what it holds, the kept projects and what is new.

    Returns {"folder", "holds", "folder_found", "projects", "inside", "ignored", "new"}. Each
    project carries "missing": true when it came from the folder and its folder is gone. "inside"
    is the number of folders in the projects folder (None without a readable folder), and "new"
    the names of folders the reader has neither kept nor ignored.
    """
    doc = projects.load(session)
    rows = [{**p, "missing": False} for p in projects.project_directory(session)]
    base = {"folder": doc["folder"], "holds": doc["holds"], "folder_found": False,
            "projects": rows, "inside": None, "ignored": len(doc["ignored"]), "new": []}
    if not doc["folder"]:
        return base
    try:
        found = project_scan.folder_names(doc["folder"])
    except ScanError:
        return base
    present = {name_key(n) for n in found}
    known = {name_key(p["name"]) for p in doc["projects"]} | {name_key(n) for n in doc["ignored"]}
    if doc["holds"] == SEVERAL:
        rows = [{**r, "missing": r["from_folder"] and name_key(r["name"]) not in present} for r in rows]
    new = [n for n in found if name_key(n) not in known] if doc["holds"] == SEVERAL else []
    return {**base, "folder_found": True, "projects": rows, "inside": len(found),
            "new": new[:project_scan.MAX_LISTED]}


def checked_kept(scan: Scan, holds: str, kept: list[dict]) -> list[dict]:
    """The ticked rows of a review as projects to store, or ValueError.

    Every kept name must be a folder the scan found (for several projects) or the folder itself
    (for one project), so a request cannot invent a project "from the folder". Whether a project
    has its own note is taken from the scan, never from the request. A folder whose name is too
    long for a project is refused with a sentence that names it.
    """
    if holds == ONE:
        allowed = {name_key(scan.own.name): scan.own}
    elif holds == SEVERAL:
        allowed = {name_key(c.name): c for c in scan.folders}
    else:
        raise ValueError("Say whether the folder holds several projects or is one project.")
    out = []
    for row in kept:
        name = str(row.get("name") or "") if isinstance(row, dict) else ""
        candidate = allowed.get(name_key(name))
        if candidate is None:
            raise ValueError(f"{clean_line(name, NAME_MAX) or 'A project'} is not a folder Spyglass found there.")
        if not _keepable(candidate.name):
            raise ValueError(f"The folder {clean_line(candidate.name, 40)} has a name of more than {NAME_MAX} "
                             "characters, so it cannot be kept as a project. Untick it, or give the folder a shorter name.")
        out.append({"name": candidate.name, "description": row.get("description") or "",
                    "has_note": candidate.has_note})
    return out


def listed_keys(scan: Scan) -> set[str] | None:
    """The keys of the folders a cut scan listed, or None when the scan lists every folder.

    A review of a cut list must not drop a kept project whose folder was not shown.
    """
    return {name_key(c.name) for c in scan.folders} if scan.truncated else None
