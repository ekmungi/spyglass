"""The Profile page's actions: read the profile and change one part of it at a time.

Each write loads the stored profile (or starts an empty one), changes one part and saves it
through `save_profile`, the function the page's own address uses, so the same limits apply. A
profile may be stored incomplete; the answer of every write says what is still missing.

The Profile page holds the text about the reader and the lines to leave out. The areas of interest
and their details are kept on the Following page, so their actions are in `area_actions.py`. The
three topic actions below change topics without an area; no page shows those any more, so they
belong to no page an assistant works on ("topics") and stay only for outside programs.
"""

from collections.abc import Callable
from functools import wraps

from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from spyglass_service.radar.actions.registry import Action, ActionContext, ActionError, register
from spyglass_service.radar.profile import (
    PROFILE_WRITE_LOCK,
    ProfileError,
    get_profile,
    profile_complete,
    save_profile,
)

PAGE = "profile"
# The page of the topic actions: no page shows a topic without its area, so no assistant runs them.
TOPICS_PAGE = "topics"
# The same limits as the profile document (radar/profile.py); named here to say them in plain words.
MAX_STATEMENT, MAX_TOPICS, MAX_AVOID = 2000, 100, 50
# What is missing from a profile that is not complete, in the words of the pages that fill it in.
_NEED_STATEMENT = "a description of you"
_NEED_SECTION = "at least one area of interest, on the Following page"


# Every write reads the stored profile, changes one part and saves it all, so two writes at the
# same moment would lose one change. One lock makes them follow each other (Spyglass is one process);
# the area functions of the Following page take the same lock.
_WRITE_LOCK = PROFILE_WRITE_LOCK


def _serial(run: Callable[[ActionContext, BaseModel], dict]) -> Callable[[ActionContext, BaseModel], dict]:
    """`run` made to hold the write lock for the whole read-change-save."""
    @wraps(run)
    def locked(ctx: ActionContext, args: BaseModel) -> dict:
        """Run under the lock."""
        with _WRITE_LOCK:
            return run(ctx, args)
    return locked


class _Input(BaseModel):
    """Base of every input: unknown fields are an error, so a misspelt field is noticed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoInput(_Input):
    """An action that takes nothing."""


class StatementInput(_Input):
    """The text that describes the reader."""

    statement: str = Field(min_length=1, max_length=MAX_STATEMENT)


class TopicInput(_Input):
    """A topic, by its name, optionally tied to a section by key (empty means none)."""

    name: str = Field(min_length=1, max_length=200)
    section: str = Field(default="", max_length=32)


class TopicNameInput(_Input):
    """A topic, by its name."""

    name: str = Field(min_length=1, max_length=200)


class AvoidInput(_Input):
    """A phrase for things to leave out."""

    text: str = Field(min_length=1, max_length=200)


def _empty() -> dict:
    """A profile with nothing in it, the starting point of the first write."""
    return {"version": 0, "statement": "", "sections": [], "topics": [], "avoid": []}


def _missing(doc: dict | None) -> list[str]:
    """What a profile still needs before it counts as complete."""
    doc = doc or {}
    need = []
    if not str(doc.get("statement") or "").strip():
        need.append(_NEED_STATEMENT)
    if not any(isinstance(s, dict) and s.get("key") for s in doc.get("sections") or []):
        need.append(_NEED_SECTION)
    return need


def profile_state(doc: dict | None) -> dict:
    """Whether a profile is complete and what it still misses, without any of its text."""
    return {"complete": profile_complete(doc), "missing": _missing(doc)}


def _answer(doc: dict | None) -> dict:
    """The profile with whether it is complete and what is missing."""
    return {"profile": doc, **profile_state(doc)}


def _load(session: Session) -> dict:
    """The stored profile as a copy to change, or an empty one."""
    return get_profile(session) or _empty()


def _store(session: Session, doc: dict) -> dict:
    """Save `doc` through the page's own function and answer; a refusal becomes a plain sentence."""
    try:
        return _answer(save_profile(session, doc))
    except ProfileError as exc:
        raise ActionError(f"The profile could not be saved: {exc}.") from exc


def _same(a: str, b: str) -> bool:
    """Whether two phrases are the same ignoring case and surrounding space."""
    return a.strip().casefold() == b.strip().casefold()


def _section_keys(doc: dict) -> list[str]:
    """The keys of the profile's sections."""
    return [s["key"] for s in doc["sections"]]


def _check_section(doc: dict, key: str) -> None:
    """Raise a plain error unless `key` is empty (no section) or names a section of the profile."""
    if key and key not in _section_keys(doc):
        known = ", ".join(_section_keys(doc)) or "none yet"
        raise ActionError(f"There is no section with the key {key}. The sections are: {known}.")


def _read(ctx: ActionContext, args: NoInput) -> dict:
    """The stored profile, whether it is complete and what is missing."""
    with ctx.session() as session:
        return _answer(get_profile(session))


def _set_statement(ctx: ActionContext, args: StatementInput) -> dict:
    """Replace the description of the reader; creates the profile when none is stored."""
    with ctx.session() as session:
        doc = _load(session)
        doc["statement"] = args.statement
        return _store(session, doc)


def _add_topic(ctx: ActionContext, args: TopicInput) -> dict:
    """Add a topic, optionally in a section."""
    with ctx.session() as session:
        doc = _load(session)
        if len(doc["topics"]) >= MAX_TOPICS:
            raise ActionError(f"A profile holds at most {MAX_TOPICS} topics.")
        if any(_same(t["name"], args.name) for t in doc["topics"]):
            raise ActionError(f"The topic {args.name} is already in the profile.")
        _check_section(doc, args.section)
        doc["topics"].append({"name": args.name, "section": args.section})
        return _store(session, doc)


def _move_topic(ctx: ActionContext, args: TopicInput) -> dict:
    """Put an existing topic in another section (an empty section means none)."""
    with ctx.session() as session:
        doc = _load(session)
        topic = next((t for t in doc["topics"] if _same(t["name"], args.name)), None)
        if topic is None:
            raise ActionError(f"The topic {args.name} is not in the profile.")
        _check_section(doc, args.section)
        topic["section"] = args.section
        return _store(session, doc)


def _remove_topic(ctx: ActionContext, args: TopicNameInput) -> dict:
    """Remove a topic by its name."""
    with ctx.session() as session:
        doc = _load(session)
        kept = [t for t in doc["topics"] if not _same(t["name"], args.name)]
        if len(kept) == len(doc["topics"]):
            raise ActionError(f"The topic {args.name} is not in the profile.")
        doc["topics"] = kept
        return _store(session, doc)


def _add_avoid(ctx: ActionContext, args: AvoidInput) -> dict:
    """Add a phrase for things to leave out."""
    with ctx.session() as session:
        doc = _load(session)
        if len(doc["avoid"]) >= MAX_AVOID:
            raise ActionError(f"A profile holds at most {MAX_AVOID} things to avoid.")
        if any(_same(a, args.text) for a in doc["avoid"]):
            raise ActionError(f"{args.text} is already in the list of things to avoid.")
        doc["avoid"].append(args.text)
        return _store(session, doc)


def _remove_avoid(ctx: ActionContext, args: AvoidInput) -> dict:
    """Remove a phrase from the things to avoid."""
    with ctx.session() as session:
        doc = _load(session)
        kept = [a for a in doc["avoid"] if not _same(a, args.text)]
        if len(kept) == len(doc["avoid"]):
            raise ActionError(f"{args.text} is not in the list of things to avoid.")
        doc["avoid"] = kept
        return _store(session, doc)


class SectionKeyInput(_Input):
    """An area, by its key: the input the area removal took when it was a Profile action."""

    key: str = Field(min_length=1, max_length=32)


def _remove_section(ctx: ActionContext, args: SectionKeyInput) -> dict:
    """Remove an area through the Following page's action; kept so that older callers keep working."""
    from spyglass_service.radar.actions.area_actions import _remove  # noqa: PLC0415 -- avoids an import cycle

    return _remove(ctx, args)


for _name, _page, _summary, _model, _writes, _run in (
    ("profile_read", PAGE, "Read the profile: who the reader is, the areas of interest with their "
     "details, the things to leave out, and whether anything is still missing.", NoInput, False, _read),
    ("profile_set_statement", PAGE, "Set the description of the reader. Creates the profile if there "
     "is none.", StatementInput, True, _set_statement),
    ("profile_add_topic", TOPICS_PAGE, "Add a topic to follow, optionally in a section (by its key).",
     TopicInput, True, _add_topic),
    ("profile_move_topic", TOPICS_PAGE, "Move a topic to another section (an empty section means none).",
     TopicInput, True, _move_topic),
    ("profile_remove_topic", TOPICS_PAGE, "Remove a topic by its name.", TopicNameInput, True,
     _remove_topic),
    ("profile_add_avoid", PAGE, "Add something to leave out of the brief.", AvoidInput, True, _add_avoid),
    ("profile_remove_avoid", PAGE, "Remove something from the list of things to leave out.",
     AvoidInput, True, _remove_avoid),
):
    register(Action(_name, _page, _summary, _model, _writes, _serial(_run) if _writes else _run))
