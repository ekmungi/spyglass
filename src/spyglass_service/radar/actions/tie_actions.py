"""The tie actions of the Following page: what a source is for, who speaks in it, and the page as the reader sees it.

`sources_set_areas` ties a source to areas, makes it general or leaves it not yet assigned;
`sources_set_kind` sets or clears its kind. Both call the shared functions of `radar/source_ties.py`,
the ones the page's own address calls; they take a source's number and answer without its name.
`sources_overview` is what the Following page shows: each area with its key, name, description and
details, and each source's number, name, host, kind, areas, switch and state, built from the page's
own read model. It holds no full address. A source's name may come from its site, so this read
counts as outside text: it comes back marked as data and raises the conversation's level, as the
feed list does. The assistants' page text is a projection of it without any name (`prompt.py`).
"""

import re
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from spyglass_service import feed_registry
from spyglass_service.models import Feed
from spyglass_service.radar import source_ties
from spyglass_service.radar.actions.area_actions import AreaKey
from spyglass_service.radar.actions.feed_actions import MAX_TIED_AREAS, KindName
from spyglass_service.radar.actions.registry import MAX_ID, Action, ActionContext, ActionError, register
from spyglass_service.radar.following import following_view
from spyglass_service.radar.following_errors import FollowingError
from spyglass_service.radar.profile_defaults import profile_sections

PAGE = "sources"


class _Input(BaseModel):
    """Base of every input: unknown fields are an error, so a misspelt field is noticed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoInput(_Input):
    """An action that takes nothing."""


class SetAreasInput(_Input):
    """A source and what it is for: `areas` (keys; an empty list means not yet assigned) or `general`."""

    id: int = Field(ge=1, le=MAX_ID)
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

    id: int = Field(ge=1, le=MAX_ID)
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


def _area_names(session, keys: list[str]) -> str:
    """The names of areas by their keys, for the step the reader sees."""
    labels = {s["key"]: s.get("label") or s["key"] for s in profile_sections(session)}
    return ", ".join(labels.get(k, k) for k in keys)


def _set_areas(ctx: ActionContext, args: SetAreasInput) -> dict:
    """Tie a source to areas, make it general, or leave it not yet assigned.

    The answer holds the source's number and the reader's own areas, never its name: a name can
    come from the source's site, and this action must not bring outside text into a conversation.
    """
    with ctx.session() as session:
        feed = _shared(lambda: source_ties.set_source_areas(session, args.id, areas=args.areas,
                                                            general=args.general))
        keys, general = source_ties.read_areas(feed.areas, builtin=_builtin(feed))
        detail = "every area" if general else (_area_names(session, keys) or "not yet assigned")
        return {"id": feed.id, "areas": keys, "general": general,
                "label": "Changed what the source is for", "detail": detail}


def _set_kind(ctx: ActionContext, args: SetKindInput) -> dict:
    """Set who speaks in a source, or clear it; the answer holds no name (see `_set_areas`)."""
    with ctx.session() as session:
        feed = _shared(lambda: source_ties.set_source_kind(session, args.id, args.kind))
        return {"id": feed.id, "kind": feed.source_kind, "label": "Set the kind of the source",
                "detail": source_ties.KIND_LABELS.get(feed.source_kind or "", "no kind")}


_HOST_CHARS = re.compile(r"^[a-z0-9.-]{1,253}$")


def source_host(address: str | None) -> str | None:
    """The host of a source's address in lower case ASCII, without path or query; None when it has
    none (a built-in entry) or when the host is not a plain name."""
    try:
        host = urlsplit(address or "").hostname
        ascii_host = host.encode("idna").decode("ascii") if host else None
    except (ValueError, UnicodeError):
        return None
    return ascii_host if ascii_host and _HOST_CHARS.match(ascii_host) else None


def _source(src: dict) -> dict:
    """One source as the overview shows it: its host but no address, no reason text, no counts;
    `built_in` is the kind of a built-in entry (hacker_news, community_papers) or None, and `reason`
    the fixed word of the shared reason when its newest outcome failed. A built-in's address is its
    service's own, which says nothing about the source, so it shows no host, as before."""
    return {"id": src["id"], "name": src["name"],
            "host": None if src["builtin"] else source_host(src.get("address")),
            "kind": src["kind"], "areas": list(src["areas"]), "general": bool(src["general"]),
            "built_in": src["builtin"], "enabled": bool(src["enabled"]),
            "state": src["state"], "reason": src.get("reason")}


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
