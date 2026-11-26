"""The Profile page's actions: read the profile and change one part of it at a time.

Each write loads the stored profile (or starts an empty one), changes one part and saves it
through `save_profile`, the function the page's own address uses, so the same limits apply. A
profile may be stored incomplete; the answer of every write says what is still missing.
"""

import re
import threading
from collections.abc import Callable
from functools import wraps

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlmodel import Session

from spyglass_service.radar.actions.registry import Action, ActionContext, ActionError, register
from spyglass_service.radar.profile import ProfileError, get_profile, profile_complete, save_profile

PAGE = "profile"
# The same limits as the profile document (radar/profile.py); named here to say them in plain words.
MAX_STATEMENT, MAX_SECTIONS, MAX_TOPICS, MAX_AVOID = 2000, 20, 100, 50
# What is missing from a profile that is not complete, in the words the Profile page uses.
_NEED_STATEMENT = "a description of you"
_NEED_SECTION = "at least one section for your brief"


# Every write reads the stored profile, changes one part and saves it all, so two writes at the
# same moment would lose one change. One lock makes them follow each other (Spyglass is one process).
_WRITE_LOCK = threading.Lock()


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


class AddSectionInput(_Input):
    """A new section: a label, an optional description and an optional key."""

    label: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=600)
    key: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_-]{0,31}$")


class UpdateSectionInput(_Input):
    """Changes to one section, found by its key. At least one of label and description is given."""

    key: str = Field(min_length=1, max_length=32)
    label: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=600)

    @model_validator(mode="after")
    def _something_changes(self) -> "UpdateSectionInput":
        """At least one part must be given, or there is nothing to do."""
        if self.label is None and self.description is None:
            raise ValueError("give a new label, a new description or both")
        return self


class SectionKeyInput(_Input):
    """A section, by its key."""

    key: str = Field(min_length=1, max_length=32)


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


def _answer(doc: dict | None) -> dict:
    """The profile with whether it is complete and what is missing."""
    return {"profile": doc, "complete": profile_complete(doc), "missing": _missing(doc)}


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


def _make_key(label: str, taken: list[str]) -> str:
    """A section key made from a label: lower case letters, digits and dashes, not yet in use."""
    base = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:28] or "section"
    if not base[0].isalpha():
        base = "s-" + base
    key, count = base, 2
    while key in taken:
        key = f"{base[:28]}-{count}"
        count += 1
    return key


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


def _add_section(ctx: ActionContext, args: AddSectionInput) -> dict:
    """Add a section (making its key from the label when none is given)."""
    with ctx.session() as session:
        doc = _load(session)
        keys = _section_keys(doc)
        if len(keys) >= MAX_SECTIONS:
            raise ActionError(f"A profile holds at most {MAX_SECTIONS} sections.")
        if args.key and args.key in keys:
            raise ActionError(f"A section with the key {args.key} already exists.")
        key = args.key or _make_key(args.label, keys)
        doc["sections"].append({"key": key, "label": args.label, "description": args.description})
        return _store(session, doc)


def _update_section(ctx: ActionContext, args: UpdateSectionInput) -> dict:
    """Change the label or the description of one section."""
    with ctx.session() as session:
        doc = _load(session)
        section = next((s for s in doc["sections"] if s["key"] == args.key), None)
        if section is None:
            _check_section(doc, args.key)
        if args.label is not None:
            section["label"] = args.label
        if args.description is not None:
            section["description"] = args.description
        return _store(session, doc)


def _remove_section(ctx: ActionContext, args: SectionKeyInput) -> dict:
    """Remove a section; refused while topics still point at it (the last section may go otherwise)."""
    with ctx.session() as session:
        doc = _load(session)
        _check_section(doc, args.key)
        using = [t["name"] for t in doc["topics"] if t.get("section") == args.key]
        if using:
            raise ActionError(f"These topics still use the section {args.key}: {', '.join(using)}. "
                              "Move them to another section or remove them first.")
        doc["sections"] = [s for s in doc["sections"] if s["key"] != args.key]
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


for _name, _summary, _model, _writes, _run in (
    ("profile_read", "Read the profile: who the reader is, the sections, topics and things to avoid, "
     "and whether anything is still missing.", NoInput, False, _read),
    ("profile_set_statement", "Set the description of the reader. Creates the profile if there is none.",
     StatementInput, True, _set_statement),
    ("profile_add_section", "Add a section of the brief, with a label and a short description.",
     AddSectionInput, True, _add_section),
    ("profile_update_section", "Change the label or the description of a section, found by its key.",
     UpdateSectionInput, True, _update_section),
    ("profile_remove_section", "Remove a section. Refused while topics still point at it.",
     SectionKeyInput, True, _remove_section),
    ("profile_add_topic", "Add a topic to follow, optionally in a section (by its key).",
     TopicInput, True, _add_topic),
    ("profile_move_topic", "Move a topic to another section (an empty section means none).",
     TopicInput, True, _move_topic),
    ("profile_remove_topic", "Remove a topic by its name.", TopicNameInput, True, _remove_topic),
    ("profile_add_avoid", "Add something to leave out of the brief.", AvoidInput, True, _add_avoid),
    ("profile_remove_avoid", "Remove something from the list of things to leave out.",
     AvoidInput, True, _remove_avoid),
):
    register(Action(_name, PAGE, _summary, _model, _writes, _serial(_run) if _writes else _run))
