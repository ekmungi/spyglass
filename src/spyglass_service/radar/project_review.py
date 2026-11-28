"""The review screen's data: a scan of the projects folder merged with what the reader kept before.

`review` turns a scan into the rows the reader ticks; `overview` is what the Profile tab shows
about the stored folder without opening the review. Neither writes anything.
"""

import logging

from sqlmodel import Session

from spyglass_service.radar import project_scan, projects
from spyglass_service.radar.project_scan import ONE, SEVERAL, Candidate, Scan, ScanError

logger = logging.getLogger(__name__)


def _row(candidate: Candidate, stored: dict | None, *, ticked: bool, new: bool) -> dict:
    """One row of the review screen.

    A stored description wins over the note's first paragraph, because the reader may have
    reworded it; "from_note" says that the text shown is the note's.
    """
    kept_text = stored["description"] if stored and stored["description"] else ""
    return {"name": candidate.name, "description": kept_text or candidate.description,
            "files": candidate.files, "has_note": candidate.has_note, "note": candidate.note,
            "from_note": bool(candidate.description) and not kept_text,
            "ticked": ticked, "new": new}


def review(session: Session, scan: Scan) -> dict:
    """The review screen for a scan: the conclusion, its reason and the rows for both answers.

    Returns {"folder", "name", "holds", "reason", "first_time", "several": [row], "one": row,
    "truncated"}. The first time a folder is read every folder arrives ticked. Later the reader's
    choices are kept: kept projects are ticked, ignored folders are not, and a folder that is
    neither is unticked and marked new. A folder named like a project typed by hand arrives ticked.
    """
    doc = projects.load(session)
    first_time = not projects.same_path(doc["folder"], scan.folder)
    kept = {p["name"].casefold(): p for p in doc["projects"]}
    ignored = {n.casefold() for n in doc["ignored"]}
    rows = []
    for candidate in scan.folders:
        key = candidate.name.casefold()
        stored = kept.get(key)
        known = stored is not None or key in ignored
        rows.append(_row(candidate, stored, ticked=first_time or stored is not None,
                         new=not first_time and not known))
    own = _row(scan.own, kept.get(scan.own.name.casefold()), ticked=True, new=False)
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
    present = {n.casefold() for n in found}
    known = {p["name"].casefold() for p in doc["projects"]} | {n.casefold() for n in doc["ignored"]}
    if doc["holds"] == SEVERAL:
        rows = [{**r, "missing": r["from_folder"] and r["name"].casefold() not in present} for r in rows]
    new = [n for n in found if n.casefold() not in known] if doc["holds"] == SEVERAL else []
    return {**base, "folder_found": True, "projects": rows, "inside": len(found), "new": new}


def checked_kept(scan: Scan, holds: str, kept: list[dict]) -> list[dict]:
    """The ticked rows of a review as projects to store, or ValueError.

    Every kept name must be a folder the scan found (for several projects) or the folder itself
    (for one project), so a request cannot invent a project "from the folder". Whether a project
    has its own note is taken from the scan, never from the request.
    """
    if holds == ONE:
        allowed = {scan.own.name.casefold(): scan.own}
    elif holds == SEVERAL:
        allowed = {c.name.casefold(): c for c in scan.folders}
    else:
        raise ValueError("Say whether the folder holds several projects or is one project.")
    out = []
    for row in kept:
        name = str(row.get("name") or "") if isinstance(row, dict) else ""
        candidate = allowed.get(name.strip().casefold())
        if candidate is None:
            raise ValueError(f"{name.strip() or 'A project'} is not a folder Spyglass found there.")
        out.append({"name": candidate.name, "description": row.get("description") or "",
                    "has_note": candidate.has_note})
    return out
