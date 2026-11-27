"""The Watch actions: the names the reader follows (organisations, people) and the subjects they follow.

A name is a row of the watch register and a subject is a "track"; both are changed through the same
functions the Watch page's addresses call, so the same limits and duplicate checks apply.
"""

from typing import Literal
from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlmodel import select

from spyglass_service.radar import tracks
from spyglass_service.radar.actions.registry import MAX_ID, Action, ActionContext, ActionError, register
from spyglass_service.radar.models import WatchEntity
from spyglass_service.radar.setup_state import require_judging_engine
from spyglass_service.radar.tracks import TrackError, TrackNotFound, run_track_now
from spyglass_service.radar.watch import groups, registry
from spyglass_service.radar.watch.discover import discover_detailed

PAGE = "watch"
NameKind = Literal["company", "lab", "regulator", "person", "publication"]
SubjectKind = Literal["topic", "organisation", "person", "product"]
Target = Literal["name", "subject"]
_NO_NAME = "There is no name with that number on the watch list."
_NO_SUBJECT = "There is no subject with that number."


class _Input(BaseModel):
    """Base of every input: unknown fields are an error, so a misspelt field is noticed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoInput(_Input):
    """An action that takes nothing."""


class AddNameInput(_Input):
    """A name to follow: an organisation, a lab, a regulator, a person or a publication."""

    name: str = Field(min_length=1, max_length=120)
    kind: NameKind = "company"
    category: str = Field(default="", max_length=groups.MAX_CATEGORY)
    aliases: list[str] = Field(default_factory=list, max_length=10)
    query: str | None = Field(default=None, max_length=200)
    website: str | None = Field(default=None, max_length=300)

    @field_validator("website")
    @classmethod
    def _web_address_or_nothing(cls, value: str | None) -> str | None:
        """The website is empty (kept as none) or an http or https address with a host."""
        if not value:
            return None
        parts = urlsplit(value)
        if parts.scheme.lower() not in ("http", "https") or not parts.hostname or " " in value:
            raise ValueError("the website must be empty or a web address that starts with http:// or https://")
        return value


class FollowSubjectInput(_Input):
    """A subject to follow: what the reader sees, the news search for it, its profile section and kind."""

    label: str = Field(min_length=1, max_length=tracks.MAX_LABEL)
    query: str | None = Field(default=None, max_length=tracks.MAX_QUERY)
    section: str = Field(default="", max_length=32)
    kind: SubjectKind = "topic"


class PauseInput(_Input):
    """A name or a subject, by number, and whether it is paused."""

    target: Target = "name"
    id: int = Field(ge=1, le=MAX_ID)
    paused: bool


class MoveInput(_Input):
    """A name to move to another group, or a subject to move to another profile section."""

    target: Target = "name"
    id: int = Field(ge=1, le=MAX_ID)
    to: str = Field(min_length=1, max_length=groups.MAX_CATEGORY)


class IdInput(_Input):
    """A name or a subject, by number."""

    id: int = Field(ge=1, le=MAX_ID)


class TopicInput(_Input):
    """The topic to look for organisations in."""

    topic: str = Field(min_length=2, max_length=200)


def _name(entity: WatchEntity) -> dict:
    """What an agent needs about a followed name."""
    row = registry.entity_dict(entity)
    return {k: row[k] for k in ("id", "name", "kind", "category", "status", "why", "query")}


def _subject(track: dict) -> dict:
    """What an agent needs about a followed subject."""
    return {k: track.get(k) for k in ("id", "label", "query", "section", "kind", "active")}


def _list(ctx: ActionContext, args: NoInput) -> dict:
    """The names (followed, paused and suggested) and the subjects, each with its number."""
    with ctx.session() as session:
        entities = session.exec(select(WatchEntity).order_by(WatchEntity.name)).all()
        names = [_name(e) for e in entities if e.status in registry.FOLLOWED]
        suggested = [_name(e) for e in entities if registry.shown_suggestion(e)]
    return {"names": names, "suggested": suggested,
            "subjects": [_subject(t) for t in tracks.list_tracks(ctx.engine)]}


def _add_name(ctx: ActionContext, args: AddNameInput) -> dict:
    """Follow a new name, active at once."""
    with ctx.session() as session:
        try:
            entity = registry.create_entity(session, args.name, kind=args.kind, category=args.category,
                                            aliases=args.aliases, query=args.query, website=args.website)
        except registry.DuplicateEntity as exc:
            raise ActionError(f"{exc}.") from exc
        return {**_name(entity), "label": "Added the name to the watch list", "detail": entity.name}


def _follow_subject(ctx: ActionContext, args: FollowSubjectInput) -> dict:
    """Follow a subject: store it and search for it once now; the profile's topics are not touched."""
    try:
        track = tracks.create_track(ctx.engine, label=args.label, query=args.query or args.label,
                                    section=args.section, kind=args.kind, mirror_topic=False)
    except TrackError as exc:  # includes TrackConflict
        raise ActionError(str(exc)) from exc
    new_items = run_track_now(ctx.engine, ctx.settings, track)
    return {**_subject(track), "new_items": new_items, "label": "Followed the subject", "detail": track["label"]}


def _set_paused(ctx: ActionContext, args: PauseInput) -> dict:
    """Pause or resume a name or a subject; resuming a suggested name starts following it."""
    if args.target == "subject":
        try:
            track = tracks.update_track(ctx.engine, args.id, {"active": not args.paused},
                                        mirror_topic=False)
        except TrackNotFound as exc:
            raise ActionError(_NO_SUBJECT) from exc
        label = "Paused the subject" if args.paused else "Resumed the subject"
        return {**_subject(track), "label": label, "detail": track["label"]}
    with ctx.session() as session:
        entity = registry.update_entity(session, args.id, {"status": "muted" if args.paused else "active"})
        if entity is None:
            raise ActionError(_NO_NAME)
        label = "Paused the name" if args.paused else "Resumed the name"
        return {**_name(entity), "label": label, "detail": entity.name}


def _move(ctx: ActionContext, args: MoveInput) -> dict:
    """Move a name to another group, or a subject to another section of the profile."""
    if args.target == "subject":
        try:
            track = tracks.update_track(ctx.engine, args.id, {"section": args.to}, mirror_topic=False)
        except TrackNotFound as exc:
            raise ActionError(_NO_SUBJECT) from exc
        except TrackError as exc:
            raise ActionError(str(exc)) from exc
        return {**_subject(track), "label": "Moved the subject", "detail": f"{track['label']} to {args.to}"}
    try:
        category = groups.clean_category(args.to)
    except groups.GroupError as exc:
        raise ActionError(str(exc)) from exc
    with ctx.session() as session:
        entity = registry.update_entity(session, args.id, {"category": category})
        if entity is None:
            raise ActionError(_NO_NAME)
        return {**_name(entity), "label": "Moved the name", "detail": f"{entity.name} to {category}"}


def _remove(ctx: ActionContext, args: IdInput) -> dict:
    """Stop following a name and forget its links to items."""
    with ctx.session() as session:
        entity = session.get(WatchEntity, args.id)
        name = entity.name if entity else None
        if name is None or not registry.delete_entity(session, args.id):
            raise ActionError(_NO_NAME)
    return {"removed": args.id, "label": "Removed the name from the watch list", "detail": name}


def _unfollow(ctx: ActionContext, args: IdInput) -> dict:
    """Stop following a subject; the profile topic it added goes with it."""
    try:
        track = tracks.get_track(ctx.engine, args.id)
        tracks.delete_track(ctx.engine, args.id, mirror_topic=False)
    except TrackNotFound as exc:
        raise ActionError(_NO_SUBJECT) from exc
    return {"removed": args.id, "label": "Stopped following the subject", "detail": track["label"]}


def _propose_names(ctx: ActionContext, args: TopicInput) -> dict:
    """Ask the judging model for organisations in a topic and keep the verified ones as suggestions.

    Nothing is followed: a suggested name is followed when the reader resumes it.
    """
    try:
        require_judging_engine(ctx.settings)
    except HTTPException as exc:
        raise ActionError(str(exc.detail)) from exc
    try:
        found = discover_detailed(ctx.engine, ctx.settings, args.topic)
    except RuntimeError as exc:
        raise ActionError(str(exc)) from exc
    return {"suggested": [{k: n[k] for k in ("id", "name", "kind", "category", "why")} for n in found.accepted],
            "not_confirmed": len(found.rejected), "already_known": len(found.existing),
            "label": "Looked for names to follow", "detail": f"{len(found.accepted)} suggested for {args.topic}"}


register(Action("watch_list", PAGE,
                "List the followed names, the suggested names and the followed subjects, each with its number.",
                NoInput, False, _list))
register(Action("watch_add_name", PAGE,
                "Follow a name: an organisation, lab, regulator, person or publication.",
                AddNameInput, True, _add_name))
register(Action("watch_follow_subject", PAGE,
                "Follow a subject with a news search; give its profile section (see the Profile page). "
                "It does not add a topic to the profile.",
                FollowSubjectInput, True, _follow_subject))
register(Action("watch_set_paused", PAGE,
                "Pause or resume a name or a subject (resuming a suggested name follows it).",
                PauseInput, True, _set_paused))
register(Action("watch_move", PAGE, "Move a name to another group, or a subject to another profile section "
                "(the profile itself is not changed).",
                MoveInput, True, _move))
register(Action("watch_remove", PAGE, "Stop following a name and remove it from the watch list.",
                IdInput, True, _remove))
register(Action("watch_unfollow_subject", PAGE, "Stop following a subject; the profile's topics stay as they are.",
                IdInput, True, _unfollow))
register(Action("watch_propose_names", PAGE,
                "Ask the model for organisations in a topic and keep the verified ones as suggestions to review.",
                TopicInput, True, _propose_names))
