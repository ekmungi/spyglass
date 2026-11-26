"""The other actions of the Sources page: the list, the built-in entries, sending in a link and the From you channels.

The built-in entries (Hacker News and community papers) are rows of the feed list that a collector
of their kind reads. A channel of From you (Slack, Raindrop, mail) is reported from the settings and
the collector's last run; its token is never read out, only whether it is set.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session, func, select

from spyglass_service import feed_registry
from spyglass_service.models import Feed, Item, RunLog
from spyglass_service.radar.actions.addresses import INVALID, well_formed
from spyglass_service.radar.actions.feed_actions import PAGE, feed_dict
from spyglass_service.radar.actions.registry import Action, ActionContext, ActionError, register
from spyglass_service.radar.capture import CaptureError, capture_url
from spyglass_service.radar.sources import RUN_SOURCES

# The From you channels: the collector that reports on each, the settings it needs (a name for the
# reader, the setting, and whether it is a secret) and the connector in Settings that sets it up.
_CHANNELS = (
    {"id": "slack", "name": "Slack channel", "collector": "slack", "connector": "slack",
     "needs": (("the bot token", "slack_bot_token"), ("the channel to read", "slack_capture_channel"))},
    {"id": "raindrop", "name": "Raindrop", "collector": "raindrop", "connector": "raindrop",
     "needs": (("the access token", "raindrop_token"),)},
    {"id": "gmail", "name": "Gmail label", "collector": "gmail", "connector": "mail",
     "needs": (("the address", "gmail_address"), ("the app password", "gmail_app_password"))},
)


class _Input(BaseModel):
    """Base of every input: unknown fields are an error, so a misspelt field is noticed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoInput(_Input):
    """An action that takes nothing."""


class LinkInput(_Input):
    """A link to add to From you and, optionally, the reader's own words about it."""

    url: str = Field(min_length=1, max_length=2048)
    note: str | None = Field(default=None, max_length=2000)


class BuiltinInput(_Input):
    """A built-in entry of the feed list, by kind (hacker_news or community_papers)."""

    kind: str = Field(min_length=1, max_length=40)


def _builtin_sources() -> dict[str, str]:
    """The built-in entries a reader can add, kind to name."""
    return dict(feed_registry.BUILTIN_SOURCES)


def _counts(session: Session) -> dict[str, int]:
    """Items collected for each feed address, plus those of the built-in entries by their item source."""
    rows = session.exec(select(Item.feed_url, func.count(Item.id)).where(Item.feed_url.isnot(None))  # type: ignore[union-attr]
                        .group_by(Item.feed_url)).all()
    return {url: count for url, count in rows}


def _builtin_count(session: Session, kind: str) -> int:
    """Items brought by a built-in entry (counted by the source its collector stores under)."""
    source = getattr(feed_registry, "BUILTIN_ITEM_SOURCE", {}).get(kind)
    if source is None:
        return 0
    return session.exec(select(func.count(Item.id)).where(Item.source == source)).one()


def _list(ctx: ActionContext, args: NoInput) -> dict:
    """The feed list with how many items each feed brought, and the built-in entries not yet added."""
    with ctx.session() as session:
        counts = _counts(session)
        feeds = session.exec(select(Feed).order_by(Feed.name)).all()
        shown = [{**feed_dict(f), "item_count": (_builtin_count(session, f.kind) if f.kind in _builtin_sources()
                                                 else counts.get(f.feed_url, 0)),
                  "built_in": f.kind in _builtin_sources()} for f in feeds]
        present = {f.kind for f in feeds}
    return {"feeds": shown,
            "can_add": [{"kind": kind, "name": name} for kind, name in _builtin_sources().items()
                        if kind not in present]}


def _add_builtin(ctx: ActionContext, args: BuiltinInput) -> dict:
    """Add the Hacker News or community papers entry; one that is already there stays as it is."""
    kinds = _builtin_sources()
    if args.kind not in kinds:
        raise ActionError(f"The built-in sources are: {', '.join(kinds)}.")
    with ctx.session() as session:
        existed = session.exec(select(Feed).where(Feed.kind == args.kind)).first() is not None
        feed = feed_registry.add_builtin_source(session, args.kind)
        return {**feed_dict(feed), "added": not existed,
                "label": "That source was already in the list" if existed else "Added the source",
                "detail": feed.name}


def _remove_builtin(ctx: ActionContext, args: BuiltinInput) -> dict:
    """Remove a built-in entry; the items it already brought stay where they are."""
    kinds = _builtin_sources()
    if args.kind not in kinds:
        raise ActionError(f"The built-in sources are: {', '.join(kinds)}.")
    with ctx.session() as session:
        feed = session.exec(select(Feed).where(Feed.kind == args.kind)).first()
        if feed is None:
            raise ActionError("That source is not in the list.")
        name, feed_id = feed.name, feed.id
        feed_registry.delete_feed(session, feed_id)
    return {"removed": feed_id, "kind": args.kind, "label": "Removed the source", "detail": name}


def _send_link(ctx: ActionContext, args: LinkInput) -> dict:
    """Add a link to From you now, the same way the page's Send a link box does."""
    if not well_formed(args.url):
        raise ActionError(INVALID)
    try:
        item_id = capture_url(ctx.engine, ctx.settings, args.url, note=args.note, via="manual")
    except CaptureError as exc:
        raise ActionError(str(exc)) from exc
    except ValueError as exc:  # a malformed address that the address check cannot even parse
        raise ActionError(INVALID) from exc
    scheduler = getattr(ctx.app_state, "radar_scheduler", None)
    if scheduler is not None:
        scheduler.kick_assessment()  # judge it now rather than at the next cycle
    return {"item_id": item_id, "label": "Sent the link to From you", "detail": args.url}


def _latest_run(session: Session, source: str) -> RunLog | None:
    """The newest run of one collector, or None when it never ran."""
    return session.exec(select(RunLog).where(RunLog.source == source)
                        .order_by(RunLog.id.desc())).first()  # type: ignore[attr-defined]


def _channel(session: Session, settings: Any, spec: dict) -> dict:
    """One channel's state: what is missing, or how its last run went. Secrets are only checked for being set."""
    missing = [words for words, field in spec["needs"] if not getattr(settings, field, None)]
    run = _latest_run(session, RUN_SOURCES.get(spec["collector"], spec["collector"]))
    if missing:
        state, detail = "not set up", "Missing: " + ", ".join(missing) + "."
    elif run is None:
        state, detail = "waiting for its first check", None
    elif run.status == "skipped":
        state, detail = "not checked yet", run.detail
    elif run.status == "error":
        state, detail = "failing", run.detail or "It failed without a reason."
    else:
        state, detail = "working", run.detail
    when = run and (run.finished_at or run.started_at)
    return {"id": spec["id"], "name": spec["name"], "state": state, "detail": detail,
            "missing": missing, "last_run": when.isoformat() if when else None,
            "set_up_in": f"Settings, Plugins and tools, {spec['connector']}"}


def _channel_state(ctx: ActionContext, args: NoInput) -> dict:
    """Whether each From you channel (Slack, Raindrop, mail) is set up, working or failing, and why."""
    with ctx.session() as session:
        return {"channels": [_channel(session, ctx.settings, spec) for spec in _CHANNELS]}


register(Action("sources_list", PAGE,
                "List the feeds with their state and item counts, and the built-in sources that can be added.",
                NoInput, False, _list))
register(Action("sources_add_builtin", PAGE,
                "Add a built-in source to the feed list: hacker_news or community_papers.",
                BuiltinInput, True, _add_builtin))
register(Action("sources_remove_builtin", PAGE,
                "Remove a built-in source from the feed list; what it already collected stays.",
                BuiltinInput, True, _remove_builtin))
register(Action("sources_send_link", PAGE,
                "Send a web link to From you, with an optional note, so it is read and judged now.",
                LinkInput, True, _send_link))
register(Action("sources_channel_state", PAGE,
                "Say whether each From you channel (Slack, Raindrop, mail) is set up, working or failing, and why.",
                NoInput, False, _channel_state))
