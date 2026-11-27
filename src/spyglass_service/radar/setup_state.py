"""Whether Spyglass is set up: an AI engine, an introduction, an area of interest and a source for one.

Until all of them exist nothing is collected, judged or composed, so a fresh install does nothing in
the background and says what is missing. A source counts only when it serves an area: an enabled
feed (a built-in entry included) that is general or tied to an area that exists. A watched name, a
followed subject or a from-you channel does not count on its own. An installation that already wrote
a brief keeps the older, wider rule, so it never falls back into set-up.

`setup_state` answers for the interface (`GET /api/radar/setup`), for the scheduler (which waits
until `ready`) and for the addresses that start work by hand (`require_ready` answers 409 and
names the missing steps).
"""

from fastapi import HTTPException
from sqlalchemy import Engine
from sqlmodel import Session, select

from spyglass_service.feed_registry import BUILTIN_SOURCES
from spyglass_service.models import Feed
from spyglass_service.radar import llm_chain
from spyglass_service.radar.assist import registry
from spyglass_service.radar.connector_secrets import connector_secret
from spyglass_service.radar.models import RadarBrief, RadarDoc, WatchEntity, loads
from spyglass_service.radar.profile import section_keys
from spyglass_service.radar.profile_defaults import load_profile
from spyglass_service.radar.source_ties import read_areas
from spyglass_service.radar.tracks import TRACKS_KEY

# What every AI-backed address answers (409) when no engine can answer.
NO_ENGINE_DETAIL = "No AI engine is set up yet. Add one in Settings, AI engines."
# The wording of each missing step, in the order `missing` lists them.
_STEP_WORDS = {
    "engine": "an AI engine (Settings, AI engines)",
    "introduction": "introduce yourself on the Profile page",
    "areas": "at least one area of interest on the Following page",
    "sources": "at least one source for one of your areas (the Following page)",
}


def _assistant_engine(settings, session: Session) -> bool:
    """True when at least one assistant engine can answer now."""
    return any(row["available"] for row in registry.list_engines(settings, session))


def _from_you_channel(settings) -> bool:
    """True when a channel the reader sends links through has everything it needs to be read."""
    slack = bool(connector_secret(settings, "slack_bot_token")[0]
                 and getattr(settings, "slack_capture_channel", ""))
    gmail = bool(getattr(settings, "gmail_address", None)
                 and connector_secret(settings, "gmail_app_password")[0])
    return slack or gmail or bool(connector_secret(settings, "raindrop_token")[0])


def _serves_an_area(session: Session, profile: dict | None) -> bool:
    """True when an enabled feed (a built-in entry included) is general or tied to an existing area."""
    keys = set(section_keys(profile or {}))
    for feed in session.exec(select(Feed).where(Feed.enabled == True)).all():  # noqa: E712 -- SQL
        tied, general = read_areas(feed.areas, builtin=feed.kind in BUILTIN_SOURCES)
        if general or keys.intersection(tied):
            return True
    return False


def _has_feed_or_subject(session: Session) -> bool:
    """True when an enabled feed, an active watch entry or an active followed subject exists.

    This is the older, wider rule; it applies only to an installation that already wrote a brief.
    """
    if session.exec(select(Feed.id).where(Feed.enabled == True).limit(1)).first() is not None:  # noqa: E712 -- SQL
        return True
    if session.exec(select(WatchEntity.id).where(WatchEntity.status == "active").limit(1)).first() is not None:
        return True
    row = session.get(RadarDoc, TRACKS_KEY)
    doc = loads(row.body if row else None, None)
    tracks = doc.get("tracks") if isinstance(doc, dict) else None
    return any(isinstance(t, dict) and t.get("active", True) for t in tracks or [])


def _introduced(profile: dict | None) -> bool:
    """True when the text about the reader is not empty."""
    statement = (profile or {}).get("statement")
    return isinstance(statement, str) and bool(statement.strip())


def _has_areas(profile: dict | None) -> bool:
    """True when at least one area of interest (a profile section with a key) exists."""
    sections = (profile or {}).get("sections")
    return isinstance(sections, list) and any(isinstance(s, dict) and s.get("key") for s in sections)


def setup_state(engine: Engine, settings) -> dict:
    """What is set up now.

    Returns:
        {"assistant_engine", "judging_engine", "introduced", "areas", "profile", "sources",
        "ready", "missing"}. `introduced` means the text about the reader is not empty; `areas`
        means at least one area (profile section) exists; `profile` is true only when both hold;
        `sources` means an enabled feed serves an area that exists or is general (see the module
        text), or, once a brief exists, any enabled feed, followed name or subject, or channel.
        An engine counts only when the reader set it up (a key, a switch in Settings or their own
        choice); an installed command alone never does. `ready` needs both engines, both parts
        of the profile and a source; `missing` lists "engine" (when either engine is absent),
        "introduction", "areas" and "sources", in that order.
    """
    with Session(engine) as session:
        assistant = _assistant_engine(settings, session)
        stored = load_profile(session)
        sources = _serves_an_area(session, stored)
        if not sources and session.exec(select(RadarBrief.id).limit(1)).first() is not None:
            # An installation that already wrote a brief is never sent back into set-up by the stricter rule.
            sources = _has_feed_or_subject(session) or _from_you_channel(settings)
    introduced, has_areas = _introduced(stored), _has_areas(stored)
    judging = llm_chain.any_configured(settings)  # a paused engine is still set up
    # Both jobs need an engine the reader set up: the assistant answers and the judging reads stories.
    missing = [name for name, ok in (("engine", assistant and judging), ("introduction", introduced),
                                     ("areas", has_areas), ("sources", sources)) if not ok]
    return {"assistant_engine": assistant, "judging_engine": judging, "introduced": introduced,
            "areas": has_areas, "profile": introduced and has_areas, "sources": sources,
            "ready": not missing, "missing": missing}


def missing_sentence(missing: list[str]) -> str:
    """A plain sentence naming the steps still to do, for an error's `detail`."""
    words = [_STEP_WORDS[name] for name in missing]
    return "Spyglass is not set up yet. Still needed: " + "; ".join(words) + "."


def require_ready(engine: Engine, settings) -> None:
    """Raise HTTP 409 naming the missing steps when Spyglass is not set up."""
    state = setup_state(engine, settings)
    if not state["ready"]:
        raise HTTPException(status_code=409, detail=missing_sentence(state["missing"]))


def require_assistant_engine(engine: Engine, settings) -> None:
    """Raise HTTP 409 when no assistant engine can answer, with the wording the interface shows."""
    with Session(engine) as session:
        if not _assistant_engine(settings, session):
            raise HTTPException(status_code=409, detail=NO_ENGINE_DETAIL)


def require_judging_engine(settings) -> None:
    """Raise HTTP 409 when no engine of the judging chain can answer (discovery, the review)."""
    if not llm_chain.any_configured(settings):
        raise HTTPException(status_code=409, detail=NO_ENGINE_DETAIL)
