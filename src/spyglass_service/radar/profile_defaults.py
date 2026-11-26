"""Reading the stored profile: who the reader is, the sections items are sorted into, and topics.

The profile is one JSON document (RadarDoc key "profile"). It is sent to the model that
judges relevance, so it holds only public topics and never internal project detail.
Spyglass has no built-in profile: until the reader writes one, nothing is stored and every
reader of the profile receives `None`.
"""

from sqlmodel import Session

from spyglass_service.radar.models import RadarDoc, loads

PROFILE_KEY = "profile"


def load_profile(session: Session) -> dict | None:
    """The stored profile document, or None when none has been saved.

    The document may hold only some of its parts (a statement and no section, say); callers that
    need sections must treat an incomplete profile like none (see `profile_complete`).
    """
    row = session.get(RadarDoc, PROFILE_KEY)
    profile = loads(row.body if row else None, None)
    return profile if isinstance(profile, dict) and profile else None


def profile_complete(doc: dict | None) -> bool:
    """True when `doc` has a non-empty statement and at least one section."""
    if not isinstance(doc, dict):
        return False
    statement = doc.get("statement")
    sections = doc.get("sections")
    return bool(isinstance(statement, str) and statement.strip()
                and isinstance(sections, list) and any(isinstance(s, dict) and s.get("key")
                                                       for s in sections))


def profile_sections(session: Session) -> list[dict]:
    """The stored profile's sections, or an empty list when there is no profile or no section."""
    doc = load_profile(session) or {}
    sections = doc.get("sections")
    return [s for s in sections if isinstance(s, dict)] if isinstance(sections, list) else []


def section_label(session: Session, key: str) -> str:
    """Display label for a section key; the key itself when the profile does not define it."""
    for section in profile_sections(session):
        if section.get("key") == key:
            return str(section.get("label") or key)
    return key
