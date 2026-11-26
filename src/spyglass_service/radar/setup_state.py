"""Whether Spyglass is set up: an AI engine, a profile and at least one source.

Until all three exist nothing is collected, judged or composed, so a fresh install does nothing in
the background and says what is missing. `setup_state` answers for the interface (`GET
/api/radar/setup`), for the scheduler (which waits until `ready`) and for the addresses that start
work by hand (`require_ready` answers 409 and names the missing steps).
"""

from fastapi import HTTPException
from sqlalchemy import Engine
from sqlmodel import Session, select

from spyglass_service.models import Feed
from spyglass_service.radar import llm_chain
from spyglass_service.radar.assist import registry
from spyglass_service.radar.connector_secrets import connector_secret
from spyglass_service.radar.models import RadarDoc, WatchEntity, loads
from spyglass_service.radar.profile_defaults import load_profile, profile_complete
from spyglass_service.radar.tracks import TRACKS_KEY

# What every AI-backed address answers (409) when no engine can answer.
NO_ENGINE_DETAIL = "No AI engine is set up yet. Add one in Settings, AI engines."
# The wording of each missing step, in the order `missing` lists them.
_STEP_WORDS = {
    "engine": "an AI engine (Settings, AI engines)",
    "profile": "a profile (the Profile page)",
    "sources": "at least one source (the Sources page)",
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


def _has_feed_or_subject(session: Session) -> bool:
    """True when an enabled feed, an active watch entry or an active followed subject exists."""
    if session.exec(select(Feed.id).where(Feed.enabled == True).limit(1)).first() is not None:  # noqa: E712 -- SQL
        return True
    if session.exec(select(WatchEntity.id).where(WatchEntity.status == "active").limit(1)).first() is not None:
        return True
    row = session.get(RadarDoc, TRACKS_KEY)
    doc = loads(row.body if row else None, None)
    tracks = doc.get("tracks") if isinstance(doc, dict) else None
    return any(isinstance(t, dict) and t.get("active", True) for t in tracks or [])


def setup_state(engine: Engine, settings) -> dict:
    """What is set up now.

    Returns:
        {"assistant_engine", "judging_engine", "profile", "sources", "ready", "missing"}. The
        profile counts only when complete (a statement and a section). An engine counts only
        when the reader set it up (a key, a switch in Settings or their own choice); an installed
        command alone never does. `ready` needs both engines, a complete profile and a source;
        `missing` lists "engine" (when either engine is absent), "profile" and "sources", in
        that order.
    """
    with Session(engine) as session:
        assistant = _assistant_engine(settings, session)
        profile = profile_complete(load_profile(session))
        sources = _has_feed_or_subject(session) or _from_you_channel(settings)
    judging = llm_chain.any_configured(settings)  # a paused engine is still set up
    # Both jobs need an engine the reader set up: the assistant answers and the judging reads stories.
    missing = [name for name, ok in (("engine", assistant and judging), ("profile", profile),
                                     ("sources", sources)) if not ok]
    return {"assistant_engine": assistant, "judging_engine": judging, "profile": profile,
            "sources": sources, "ready": not missing, "missing": missing}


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
