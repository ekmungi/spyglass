"""The upgrade step for a data folder made by release 0.43.0 or earlier.

Until release 0.70 Spyglass judged a reader with no profile against a built-in one, searched the
news for that profile's topics, and always read Hacker News and community papers. Now none of that
is built in. So that an existing reader keeps receiving what they received, this step runs once at
start and writes into the folder what used to be implied:

- the built-in profile, but only when the folder has no stored profile or the stored one has no
  section (release 0.43.0 judged on its built-in profile in that case too); a stored profile with
  a section is kept;
- an entry for Hacker News (with the search it always ran) and one for community papers in the feed
  list, switched on;
- a followed subject for each topic of the profile, so the news search keeps looking for it. A
  topic that cannot be a subject (a control character in its name, no name, not a topic at all)
  is skipped with a log line and named in the result; it never stops the step.

It also takes one thing back. Earlier releases stored the switch of the Codex engine but never ran
Codex. This release does run it, and Codex can read files on the computer, so a switch stored
before the reader could know that is set to off, once. The reader switches it on again knowingly.

A folder that holds no item, no feed and no stored profile is a new one and gets nothing. Either
way a marker is stored, so the step never runs twice, and a new folder never receives the old
profile later. The whole step is one transaction: a failure leaves the folder as it was.
The text of the old built-in profile lives only in this module.
"""

import copy
import logging

from sqlalchemy import Engine
from sqlmodel import Session, select

from spyglass_service.feed_registry import add_builtin_source
from spyglass_service.models import Feed, Item
from spyglass_service.config import save_overlay
from spyglass_service.radar.models import RadarDoc, dumps, loads, utcnow
from spyglass_service.radar.profile_defaults import PROFILE_KEY, load_profile
from spyglass_service.radar.sources.news_search import query_from_name
from spyglass_service.radar.tracks import MAX_LABEL, MAX_QUERY, TrackError, add_subjects, clean_text

logger = logging.getLogger(__name__)

# The RadarDoc that records the step has run (or was not needed).
UPGRADE_KEY = "upgrade_070"
# The RadarDoc that holds the engines' switches (the registry's own key; a test keeps them equal).
ENGINES_KEY = "engines"
# The setting that switches Codex on from outside the page.
CODEX_SETTING = "assist_codex_cli_enabled"

# The search Hacker News ran besides the front page, which the new entry keeps for an old reader.
OLD_HN_SEARCH = "AI OR LLM OR GPT OR Claude OR agents OR OpenAI OR Anthropic OR model"

_OLD_SECTIONS: list[dict] = [
    {"key": "models", "label": "Models & platforms",
     "description": "Major model releases and platform or product updates from AI companies."},
    {"key": "labs", "label": "Labs & research",
     "description": "What the major AI research labs publish: blog posts, notable research, "
                    "technical reports."},
    {"key": "agents", "label": "Building with agents",
     "description": "Practical agent engineering: harnesses, MCP servers, coding agents, "
                    "skills, memory, how-to guides and useful repositories."},
    {"key": "health", "label": "Healthcare AI & medtech",
     "description": "AI in healthcare and medical imaging; validation and regulation of "
                    "AI systems used in clinical settings."},
    {"key": "industry", "label": "Industry & use cases",
     "description": "How companies in different industries put AI to use; adoption reports "
                    "and case studies."},
    {"key": "direction", "label": "Where AI is heading",
     "description": "Strategy, economics, policy and well-argued views on the direction of "
                    "the AI industry."},
]

# The profile of release 0.43.0, which every reader without a stored profile was judged against.
_OLD_PROFILE: dict = {
    "version": 1,
    "statement": (
        "Someone who follows AI closely and builds with AI agents, and wants a short daily "
        "picture of AI and the fields they care about."
    ),
    "sections": _OLD_SECTIONS,
    "topics": [
        {"name": "New model releases", "section": "models"},
        {"name": "Open-weights models", "section": "models"},
        {"name": "Agent tooling and coding agents", "section": "agents"},
        {"name": "Evaluation methods for AI systems", "section": "labs"},
        {"name": "AI in medical imaging", "section": "health"},
        {"name": "AI regulation", "section": "health"},
        {"name": "AI in science", "section": "industry"},
        {"name": "Industry adoption of AI", "section": "industry"},
    ],
    "avoid": [
        "Consumer gadget deals and reviews", "Games, puzzles and entertainment",
        "Sports", "Celebrity and lifestyle", "Generic listicles with no new information",
    ],
}


def _nothing() -> dict:
    """The result of a run that changed nothing."""
    return {"ran": False, "profile_written": False, "sources_added": [], "subjects_added": [],
            "subjects_skipped": [], "codex_switched_off": False}


def _is_new_folder(session: Session) -> bool:
    """True when the folder holds no item, no feed and no stored profile."""
    return (
        session.exec(select(Item.id).limit(1)).first() is None
        and session.exec(select(Feed.id).limit(1)).first() is None
        and session.get(RadarDoc, PROFILE_KEY) is None
    )


def _write_doc(session: Session, key: str, body: dict) -> None:
    """Add or replace a RadarDoc row without committing."""
    row = session.get(RadarDoc, key)
    if row is None:
        session.add(RadarDoc(key=key, body=dumps(body)))
    else:
        row.body, row.updated_at = dumps(body), utcnow()
        session.add(row)


def _subject_for(topic: object, sections: list[str]) -> dict:
    """The followed subject for one profile topic.

    The label is the topic's name, the query a search for that name, and the section the topic's
    own, or the first section when the topic has none or names one the profile does not hold.

    Raises:
        TrackError: The topic is not a topic, or its name is not acceptable as a label.
    """
    if not isinstance(topic, dict):
        raise TrackError("the topic is not an entry with a name")
    name = clean_text(topic.get("name"), 10_000, "label")
    query = clean_text(query_from_name(name), 10_000, "query")
    section = topic.get("section")
    return {
        "label": name[:MAX_LABEL].rstrip(), "query": query[:MAX_QUERY].rstrip(), "kind": "topic",
        "section": section if section in sections else sections[0],
    }


def _subjects_for(profile: dict) -> tuple[list[dict], list[str]]:
    """A followed subject for each topic of `profile`, and the names of the topics skipped.

    No subject is made when the profile has no section. A topic that cannot be a subject is
    skipped with one log line each.
    """
    sections = [s.get("key") for s in profile.get("sections") or [] if isinstance(s, dict)]
    sections = [key for key in sections if key]
    topics = profile.get("topics")
    if not sections or not isinstance(topics, list):
        return [], []
    subjects: list[dict] = []
    skipped: list[str] = []
    for topic in topics:
        try:
            subjects.append(_subject_for(topic, sections))
        except TrackError as exc:
            shown = str(topic.get("name", "") if isinstance(topic, dict) else topic)[:80]
            logger.warning("Skipped the topic %r as a followed subject: %s", shown, exc)
            skipped.append(shown)
    return subjects, skipped


def _missing_kinds(session: Session) -> list[str]:
    """The built-in kinds that have no entry in the feed list yet."""
    present = set(session.exec(select(Feed.kind)).all())
    return [kind for kind in ("hacker_news", "community_papers") if kind not in present]


def _switch_codex_off(session: Session) -> bool:
    """Set a stored Codex switch to off without committing; True when one was on."""
    row = session.get(RadarDoc, ENGINES_KEY)
    doc = loads(row.body if row else None, None)
    engines = doc.get("engines") if isinstance(doc, dict) else None
    conf = engines.get("codex_cli") if isinstance(engines, dict) else None
    if not isinstance(conf, dict) or conf.get("enabled") is not True:
        return False
    _write_doc(session, ENGINES_KEY,
               {**doc, "engines": {**engines, "codex_cli": {**conf, "enabled": False}}})
    return True


def _upgrade(session: Session) -> dict:
    """The work of the step inside the caller's transaction; the caller commits."""
    result = {**_nothing(), "ran": True}
    result["codex_switched_off"] = _switch_codex_off(session)
    profile = load_profile(session)
    # Release 0.43.0 used its built-in profile whenever the stored one had no sections.
    if profile is None or not profile.get("sections"):
        profile = copy.deepcopy(_OLD_PROFILE)
        _write_doc(session, PROFILE_KEY, profile)
        result["profile_written"] = True
    for kind in _missing_kinds(session):
        text = OLD_HN_SEARCH if kind == "hacker_news" else ""
        add_builtin_source(session, kind, search_text=text, commit=False)
        result["sources_added"].append(kind)
    subjects, skipped = _subjects_for(profile)
    added = add_subjects(session, subjects)
    result["subjects_added"] = [t["label"] for t in added]
    result["subjects_skipped"] = skipped
    _write_doc(session, UPGRADE_KEY, {**result, "ran_at": utcnow().isoformat()})
    return result


def run_upgrade_070(engine: Engine, settings: object) -> dict:
    """Run the step once for this data folder; a later call changes nothing.

    Args:
        engine: Database engine of the data folder.
        settings: The runtime settings. Only the Codex switch is read, and set to off with the
            stored one; nothing else comes from outside the folder.

    Returns:
        {"ran": bool, "profile_written": bool, "sources_added": [kind], "subjects_added": [label],
        "subjects_skipped": [topic name], "codex_switched_off": bool}.
        `ran` is False when the step already ran and for a new folder.

    Raises:
        Exception: Whatever failed inside the step, after everything it did was rolled back.
    """
    with Session(engine) as session:
        if session.get(RadarDoc, UPGRADE_KEY) is not None:
            return _nothing()
        try:
            if _is_new_folder(session):
                _write_doc(session, UPGRADE_KEY, {"new_folder": True, "ran_at": utcnow().isoformat()})
                session.commit()
                return _nothing()
            result = _upgrade(session)
            session.commit()
        except Exception:
            session.rollback()
            raise
    # The same switch can also be on as a setting; it goes off with the stored one. This is done
    # after the folder's own changes are safe, and only where the settings can be stored.
    if getattr(settings, CODEX_SETTING, False) is True and hasattr(settings, "overlay_path"):
        save_overlay(settings, {CODEX_SETTING: False})
        setattr(settings, CODEX_SETTING, False)
        result["codex_switched_off"] = True
    if result["codex_switched_off"]:
        logger.info("The Codex switch stored by an earlier release was set to off: Codex was "
                    "never run before, and it can read files. Switch it on again in Settings.")
    logger.info(
        "Upgraded the data folder: profile written %s, sources added %s, %d subjects followed, "
        "%d topics skipped.",
        result["profile_written"], result["sources_added"], len(result["subjects_added"]),
        len(result["subjects_skipped"]),
    )
    return result
