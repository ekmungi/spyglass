"""The tie actions of the Following page: what a source is for, who speaks in it, and the page as the reader sees it.

`sources_set_areas` ties a source to areas, makes it general or leaves it not yet assigned;
`sources_set_kind` sets or clears its kind. Both call the shared functions of `radar/source_ties.py`,
the ones the page's own address calls. `sources_overview` is what the Following page shows: each
area with its key, name, description and details, and each source's number, name, kind, areas and
state, built from the page's own read model. It holds no address. A source's name may come from
its site, so the assistants receive these results marked as data.
"""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from spyglass_service import feed_registry
from spyglass_service.models import Feed
from spyglass_service.radar import source_ties
from spyglass_service.radar.actions.feed_actions import MAX_TIED_AREAS, AreaKey, KindName
from spyglass_service.radar.actions.registry import Action, ActionContext, ActionError, register
from spyglass_service.radar.following import following_view
from spyglass_service.radar.following_errors import FollowingError

PAGE = "sources"


class _Input(BaseModel):
    """Base of every input: unknown fields are an error, so a misspelt field is noticed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoInput(_Input):
    """An action that takes nothing."""


class SetAreasInput(_Input):
    """A source and what it is for: `areas` (keys; an empty list means not yet assigned) or `general`."""

    id: int = Field(ge=1)
    areas: list[AreaKey] | None = Field(default=None, max_length=MAX_TIED_AREAS)
    general: bool | None = None

    @model_validator(mode="after")
    def _something_changes(self) -> "SetAreasInput":
        """One of the two must be given, or there is nothing to do."""
        if self.areas is None and self.general is None:
            raise ValueError("give the areas or general")
        return self


class SetKindInput(_Input):
    """A source and its kind; null clears the kind."""

    id: int = Field(ge=1)
    kind: KindName | None


def _builtin(feed: Feed) -> bool:
    """Whether a row is one of the two built-in sources."""
    return feed.kind in feed_registry.BUILTIN_SOURCES


def _shared(change) -> Feed:
    """Run one change of `radar/source_ties.py`; its refusal becomes the action's plain sentence."""
    try:
        return change()
    except FollowingError as exc:
        raise ActionError(str(exc)) from exc


def _set_areas(ctx: ActionContext, args: SetAreasInput) -> dict:
    """Tie a source to areas, make it general, or leave it not yet assigned."""
    with ctx.session() as session:
        feed = _shared(lambda: source_ties.set_source_areas(session, args.id, areas=args.areas,
                                                            general=args.general))
        keys, general = source_ties.read_areas(feed.areas, builtin=_builtin(feed))
        return {"id": feed.id, "areas": keys, "general": general,
                "label": "Changed what the source is for", "detail": feed.name}


def _set_kind(ctx: ActionContext, args: SetKindInput) -> dict:
    """Set who speaks in a source, or clear it."""
    with ctx.session() as session:
        feed = _shared(lambda: source_ties.set_source_kind(session, args.id, args.kind))
        return {"id": feed.id, "kind": feed.source_kind, "label": "Set the kind of the source",
                "detail": feed.name}


def _source(src: dict) -> dict:
    """One source as the overview shows it: no address, no reason text, no counts of stories."""
    return {"id": src["id"], "name": src["name"], "kind": src["kind"], "areas": list(src["areas"]),
            "general": bool(src["general"]), "built_in": src["builtin"] is not None,
            "state": src["state"]}


def _overview(ctx: ActionContext, args: NoInput) -> dict:
    """The Following page as the reader sees it: the areas, the sources and their ties, and counts."""
    with ctx.session() as session:
        view = following_view(session, ctx.settings)
    listed = [s for area in view["areas"] for s in area["sources"]] + view["general"] + view["unassigned"]
    unique = {src["id"]: _source(src) for src in listed}
    sources = sorted(unique.values(), key=lambda s: ((s["name"] or "").casefold(), s["id"]))
    present = {src["builtin"] for src in listed if src["builtin"]}
    return {
        "areas": [{"key": a["key"], "label": a["label"], "description": a["description"],
                   "details": list(a["details"])} for a in view["areas"]],
        "sources": sources,
        "built_in_sources_not_added": [{"kind": kind, "name": name} for kind, name
                                       in feed_registry.BUILTIN_SOURCES.items() if kind not in present],
        "counts": {"areas": len(view["areas"]), "sources": len(sources),
                   "general": sum(1 for s in sources if s["general"]),
                   "not_yet_assigned": sum(1 for s in sources if not s["general"] and not s["areas"]),
                   "failing": sum(1 for s in sources if s["state"] == "failing")},
        "earlier_way": dict(view["earlier"]),
    }


register(Action("sources_overview", PAGE,
                "Read the Following page as the reader sees it: each area with its key, name, "
                "description and details, and each source with its number, name, kind and areas.",
                NoInput, False, _overview))
register(Action("sources_set_areas", PAGE,
                "Say what a source is for: tie it to areas by their keys, make it general (it serves "
                "every area), or give an empty list to leave it not yet assigned.",
                SetAreasInput, True, _set_areas))
register(Action("sources_set_kind", PAGE,
                "Set who speaks in a source: authorities, organisations, research, news or voices; "
                "null clears it.", SetKindInput, True, _set_kind))
