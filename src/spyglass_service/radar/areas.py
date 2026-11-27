"""Areas of interest and their details: the small changes the Following page and the assistants share.

An area is a profile section (key, name as `label`, `description`); a detail of an area is a profile
topic whose `section` is the area's key. Everything is stored in the one profile document, through
`save_profile` (its limits and version bump) under `PROFILE_WRITE_LOCK`; there is no second store.
Removing an area also removes its details; its key leaves every source in the same commit, because
`save_profile` does that for every route that removes an area.

Each function commits one change and raises `FollowingError` (one plain sentence, nothing changed)
when it refuses. A function that reads the profile starts from an empty one when none is stored.
"""

import re

from sqlmodel import Session

from spyglass_service.radar import source_ties
from spyglass_service.radar.following_errors import AreaNotFound, FollowingError
from spyglass_service.radar.profile import (
    PROFILE_WRITE_LOCK,
    ProfileError,
    get_profile,
    save_profile,
)

__all__ = ["AreaNotFound", "FollowingError", "ProfileError", "add_area", "add_detail", "area_impact",
           "make_area_key", "move_area", "remove_area", "remove_detail", "set_details", "update_area"]

# The limits of the profile document, said in the words of the page.
MAX_AREAS, MAX_DETAILS, MAX_NAME, MAX_DESCRIPTION = 20, 100, 200, 600
_KEY = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")


def _empty() -> dict:
    """A profile with nothing in it, the starting point of the first change."""
    return {"version": 0, "statement": "", "sections": [], "topics": [], "avoid": []}


def _load(session: Session) -> dict:
    """The stored profile as a copy to change, or an empty one."""
    return get_profile(session) or _empty()


def _save(session: Session, doc: dict) -> dict:
    """Save `doc` through the profile's own function; a refusal becomes a plain sentence."""
    try:
        return save_profile(session, doc)
    except ProfileError as exc:
        session.rollback()
        raise FollowingError(f"The profile could not be saved: {exc}.") from exc


def _same(a: str, b: str) -> bool:
    """Whether two phrases are the same ignoring case, surrounding and repeated space."""
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


def _name(text: str, what: str) -> str:
    """`text` cleaned, or a refusal when it is empty or longer than a name may be."""
    clean = " ".join((text or "").split())
    if not clean or len(clean) > MAX_NAME:
        raise FollowingError(f"{what} needs a name of 1 to {MAX_NAME} characters.")
    return clean


def make_area_key(label: str, taken: list[str]) -> str:
    """A key made from a name: lower case letters, digits and dashes, not yet in `taken`."""
    base = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:28] or "area"
    if not base[0].isalpha():
        base = "a-" + base
    key, count = base, 2
    while key in taken:
        key = f"{base[:28]}-{count}"
        count += 1
    return key


def _area(doc: dict, key: str) -> dict:
    """The section dict of `key` in `doc`, or AreaNotFound naming the keys that exist."""
    for section in doc["sections"]:
        if section["key"] == key:
            return section
    known = ", ".join(s["key"] for s in doc["sections"]) or "none yet"
    raise AreaNotFound(f"There is no area with the key {key}. The areas are: {known}.")


def _check_label_free(doc: dict, label: str, *, ignore: str | None = None) -> None:
    """Refuse a name that another area already has."""
    if any(_same(s["label"], label) for s in doc["sections"] if s["key"] != ignore):
        raise FollowingError(f"There is already an area called {label}.")


def add_area(session: Session, label: str, description: str = "", key: str | None = None) -> dict:
    """Add an area; its key is made from the name unless a free one is given. Returns its section dict."""
    label = _name(label, "An area")
    description = (description or "").strip()
    if len(description) > MAX_DESCRIPTION:
        raise FollowingError(f"A description is at most {MAX_DESCRIPTION} characters.")
    if key is not None and not _KEY.fullmatch(key):
        raise FollowingError("A key must start with a letter and use only lower case letters, digits, "
                             "dashes and underscores (at most 32 characters).")
    with PROFILE_WRITE_LOCK:
        doc = _load(session)
        keys = [s["key"] for s in doc["sections"]]
        if len(keys) >= MAX_AREAS:
            raise FollowingError(f"A profile holds at most {MAX_AREAS} areas of interest.")
        if key is not None and key in keys:
            raise FollowingError(f"An area with the key {key} already exists.")
        _check_label_free(doc, label)
        section = {"key": key or make_area_key(label, keys), "label": label, "description": description}
        doc["sections"].append(section)
        _save(session, doc)
        return section


def _place(doc: dict, section: dict, position: int) -> None:
    """Put `section` at a 0-based position of the document's sections (clamped to the ends)."""
    doc["sections"].remove(section)
    doc["sections"].insert(max(0, min(position, len(doc["sections"]))), section)


def update_area(session: Session, key: str, *, label: str | None = None,
                description: str | None = None, position: int | None = None) -> dict:
    """Rename, describe and/or move an area in one change; its key and its details stay.

    Returns its section dict. Raises FollowingError when none of the three is given.
    """
    if label is None and description is None and position is None:
        raise FollowingError("There is nothing to change: give a new name, a new description or a position.")
    with PROFILE_WRITE_LOCK:
        doc = _load(session)
        section = _area(doc, key)
        if label is not None:
            label = _name(label, "An area")
            _check_label_free(doc, label, ignore=key)
            section["label"] = label
        if description is not None:
            if len(description.strip()) > MAX_DESCRIPTION:
                raise FollowingError(f"A description is at most {MAX_DESCRIPTION} characters.")
            section["description"] = description.strip()
        if position is not None:
            _place(doc, section, position)
        _save(session, doc)
        return dict(section)


def move_area(session: Session, key: str, position: int) -> list[str]:
    """Put an area at a 0-based position (clamped to the ends). Returns the keys in the new order."""
    with PROFILE_WRITE_LOCK:
        doc = _load(session)
        _place(doc, _area(doc, key), position)
        _save(session, doc)
        return [s["key"] for s in doc["sections"]]


def area_impact(session: Session, key: str) -> dict:
    """What removing an area would touch: {"details": n, "sources": m}. Raises AreaNotFound."""
    doc = _load(session)
    _area(doc, key)
    return {"details": sum(1 for t in doc["topics"] if t["section"] == key),
            "sources": source_ties.count_sources_tied_to(session, key)}


def remove_area(session: Session, key: str) -> dict:
    """Remove an area with its details, and its key from every source, in one change.

    A source left with no key becomes not yet assigned (never general). Stories already judged
    keep the old key. Returns {"details_removed": n, "sources_affected": m}; when it fails nothing
    is changed.
    """
    with PROFILE_WRITE_LOCK:
        doc = _load(session)
        section = _area(doc, key)
        details = [t for t in doc["topics"] if t["section"] == key]
        doc["sections"].remove(section)
        doc["topics"] = [t for t in doc["topics"] if t["section"] != key]
        affected = source_ties.count_sources_tied_to(session, key)
        _save(session, doc)  # the same commit takes the key out of every source
        return {"details_removed": len(details), "sources_affected": affected}


def _details_of(doc: dict, key: str) -> list[str]:
    """The names of the details of one area, in stored order."""
    return [t["name"] for t in doc["topics"] if t["section"] == key]


def set_details(session: Session, key: str, details: list[str]) -> list[str]:
    """Replace the whole list of details of one area; other areas' details stay.

    Names are cleaned, and a repeat (ignoring case) is dropped keeping the first. Returns the
    stored list.
    """
    if len(details) > MAX_DETAILS:  # before any work on the names
        raise FollowingError(f"A profile holds at most {MAX_DETAILS} details.")
    names: list[str] = []
    for text in details:
        name = _name(text, "A detail")
        if not any(_same(name, n) for n in names):
            names.append(name)
    with PROFILE_WRITE_LOCK:
        doc = _load(session)
        _area(doc, key)
        rest = [t for t in doc["topics"] if t["section"] != key]
        if len(rest) + len(names) > MAX_DETAILS:
            raise FollowingError(f"A profile holds at most {MAX_DETAILS} details.")
        doc["topics"] = rest + [{"name": n, "section": key} for n in names]
        _save(session, doc)
        return names


def add_detail(session: Session, key: str, name: str) -> list[str]:
    """Add one detail to an area. Returns the area's details."""
    name = _name(name, "A detail")
    with PROFILE_WRITE_LOCK:
        doc = _load(session)
        _area(doc, key)
        current = _details_of(doc, key)
        if any(_same(name, n) for n in current):
            raise FollowingError(f"{name} is already a detail of this area.")
        if len(doc["topics"]) >= MAX_DETAILS:
            raise FollowingError(f"A profile holds at most {MAX_DETAILS} details.")
        doc["topics"].append({"name": name, "section": key})
        _save(session, doc)
        return current + [name]


def remove_detail(session: Session, key: str, name: str) -> list[str]:
    """Remove one detail (matched ignoring case) from an area. Returns the area's remaining details."""
    with PROFILE_WRITE_LOCK:
        doc = _load(session)
        _area(doc, key)
        kept = [t for t in doc["topics"] if not (t["section"] == key and _same(t["name"], name))]
        if len(kept) == len(doc["topics"]):
            raise FollowingError(f"This area has no detail called {name}.")
        doc["topics"] = kept
        _save(session, doc)
        return _details_of(doc, key)
