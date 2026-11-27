"""The area actions of the Following page: add, rename, describe, move and remove an area, and its details.

An area of interest is stored as a profile section and a detail as a topic of its area, so these
actions keep the names the section and topic actions always had. They belong to the Following page
(internal name "sources"), where the reader keeps the areas now: its assistant may run them and the
Profile page's assistant may not. Each calls the one shared function of `radar/areas.py`, the same
one the page's own addresses call, so an area has one way to change. A result holds only the area
(its key, name, description and details) and what the profile still misses, never the text about
the reader.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlmodel import Session

from spyglass_service.radar import areas
from spyglass_service.radar.actions.profile_actions import profile_state
from spyglass_service.radar.actions.registry import Action, ActionContext, ActionError, register
from spyglass_service.radar.following_errors import FollowingError
from spyglass_service.radar.profile import get_profile

PAGE = "sources"
# The form of an area's key (the profile's key form). This is the one definition the actions, the
# assistants' rules and their page text use; every input that names an area takes `AreaKey`.
AREA_KEY_PATTERN = r"^[a-z][a-z0-9_-]{0,31}$"
AreaKey = Annotated[str, StringConstraints(pattern=AREA_KEY_PATTERN)]
# The most details that can be given together with a new area, and the form of one detail's name.
MAX_NEW_DETAILS = 20
DetailName = Annotated[str, StringConstraints(min_length=1, max_length=areas.MAX_NAME)]


class _Input(BaseModel):
    """Base of every input: unknown fields are an error, so a misspelt field is noticed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AddAreaInput(_Input):
    """A new area: its name (label), an optional description, an optional key and optional details."""

    label: str = Field(min_length=1, max_length=areas.MAX_NAME)
    description: str = Field(default="", max_length=areas.MAX_DESCRIPTION)
    key: AreaKey | None = None
    details: list[DetailName] = Field(default_factory=list, max_length=MAX_NEW_DETAILS)


class UpdateAreaInput(_Input):
    """A new name, a new description or both for one area, found by its key."""

    key: AreaKey
    label: str | None = Field(default=None, min_length=1, max_length=areas.MAX_NAME)
    description: str | None = Field(default=None, max_length=areas.MAX_DESCRIPTION)

    @model_validator(mode="after")
    def _something_changes(self) -> "UpdateAreaInput":
        """At least one part must be given, or there is nothing to do."""
        if self.label is None and self.description is None:
            raise ValueError("give a new label, a new description or both")
        return self


class MoveAreaInput(_Input):
    """An area and its new place in the list (0 is the top)."""

    key: AreaKey
    position: int = Field(ge=0, le=areas.MAX_AREAS - 1)


class AreaKeyInput(_Input):
    """An area, by its key."""

    key: AreaKey


class DetailInput(_Input):
    """A detail of one area: the area's key and the detail's name."""

    key: AreaKey
    name: str = Field(min_length=1, max_length=areas.MAX_NAME)


def area_dict(doc: dict | None, key: str) -> dict | None:
    """One area as the actions answer it: key, name (label), description and details; None when gone."""
    doc = doc or {}
    section = next((s for s in doc.get("sections") or [] if s.get("key") == key), None)
    if section is None:
        return None
    return {"key": key, "label": section.get("label") or key,
            "description": section.get("description") or "",
            "details": [t["name"] for t in doc.get("topics") or [] if t.get("section") == key]}


def _answer(session: Session, key: str | None, label: str, detail: str, **extra) -> dict:
    """The answer of an area write: the area (when it still exists), what is missing, and the step's words."""
    doc = get_profile(session)
    answer = {"area": area_dict(doc, key) if key else None, **profile_state(doc),
              "label": label, "detail": detail}
    answer.update(extra)
    return answer


def _shared(change):
    """Run one change of `radar/areas.py`; its refusal becomes the action's plain sentence."""
    try:
        return change()
    except FollowingError as exc:
        raise ActionError(str(exc)) from exc


def _label_of(session: Session, key: str) -> str:
    """The name of an area, or its key when it has none (the shared function refuses a missing one)."""
    found = area_dict(get_profile(session), key)
    return found["label"] if found else key


def _add(ctx: ActionContext, args: AddAreaInput) -> dict:
    """Add an area (its key is made from the name unless a free one is given), with its details.

    The area is stored first. When its details are then refused, the area stays and the sentence
    says so, because the reader asked for the area above all.
    """
    with ctx.session() as session:
        section = _shared(lambda: areas.add_area(session, args.label, args.description, args.key))
        if args.details:
            try:
                areas.set_details(session, section["key"], list(args.details))
            except FollowingError as exc:
                raise ActionError(f"The area {section['label']} was added, but its details were "
                                  f"not: {exc}") from exc
        return _answer(session, section["key"], "Added the area", section["label"])


def _update(ctx: ActionContext, args: UpdateAreaInput) -> dict:
    """Rename or describe an area; its key and details stay."""
    with ctx.session() as session:
        section = _shared(lambda: areas.update_area(session, args.key, label=args.label,
                                                    description=args.description))
        return _answer(session, args.key, "Changed the area", section["label"])


def _move(ctx: ActionContext, args: MoveAreaInput) -> dict:
    """Put an area at a place in the list."""
    with ctx.session() as session:
        order = _shared(lambda: areas.move_area(session, args.key, args.position))
        return _answer(session, args.key, "Moved the area", _label_of(session, args.key), keys=order)


def _remove(ctx: ActionContext, args: AreaKeyInput) -> dict:
    """Remove an area with its details, and its key from every source."""
    with ctx.session() as session:
        label = _label_of(session, args.key)
        done = _shared(lambda: areas.remove_area(session, args.key))
        return _answer(session, None, "Removed the area", label, removed=args.key, **done)


def _add_detail(ctx: ActionContext, args: DetailInput) -> dict:
    """Add a detail to an area."""
    with ctx.session() as session:
        _shared(lambda: areas.add_detail(session, args.key, args.name))
        return _answer(session, args.key, "Added the detail",
                       f"{args.name} in {_label_of(session, args.key)}")


def _remove_detail(ctx: ActionContext, args: DetailInput) -> dict:
    """Remove a detail from an area."""
    with ctx.session() as session:
        _shared(lambda: areas.remove_detail(session, args.key, args.name))
        return _answer(session, args.key, "Removed the detail",
                       f"{args.name} from {_label_of(session, args.key)}")


for _name, _summary, _model, _run in (
    ("profile_add_section", "Add an area of interest, with its name (label), a one-line "
     "description of what the reader wants to know about it and, when wanted, its details.",
     AddAreaInput, _add),
    ("profile_update_section", "Rename an area of interest or change its description, found by its key.",
     UpdateAreaInput, _update),
    ("profile_move_section", "Move an area of interest to another place in the list (0 is the top).",
     MoveAreaInput, _move),
    ("profile_remove_section", "Remove an area of interest with its details; every source tied to it "
     "loses that tie.", AreaKeyInput, _remove),
    ("profile_add_detail", "Add a detail (a short, more specific subject) to an area, by the area's key.",
     DetailInput, _add_detail),
    ("profile_remove_detail", "Remove a detail from an area, by the area's key and the detail's name.",
     DetailInput, _remove_detail),
):
    register(Action(_name, PAGE, _summary, _model, True, _run))
