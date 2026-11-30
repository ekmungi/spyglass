"""The feed actions of the Sources page: find a site's feed, test it, add it, switch it, rename it, remove it.

Reading a site is the slow, unreliable part, so it runs under a time limit and changes nothing. A feed
is stored only after one check has passed, as a row made from that check (the same row `add_feed` makes).
"""

import logging
import tempfile
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session, select

from spyglass_service import feed_discovery, feed_registry
from spyglass_service.collectors.rss import resolve_feed_url
from spyglass_service.feed_discovery import DiscoverResult, discover
from spyglass_service.feed_http import classify_feed_error, is_web_feed_address, use_browser_user_agent
from spyglass_service.feed_registry import NotAFeedError, get_feed, update_feed
from spyglass_service.feed_removal import remove_feed_with_items
from spyglass_service.models import Feed
from spyglass_service.radar import netguard, source_ties
from spyglass_service.radar.actions.addresses import PRIVATE, refusal
from spyglass_service.radar.actions.area_actions import AreaKey
from spyglass_service.radar.actions.limits import TIMEOUT_SENTENCE, run_within
from spyglass_service.radar.actions.registry import MAX_ID, Action, ActionContext, ActionError, register
from spyglass_service.radar.following_errors import FollowingError
from spyglass_service.radar.profile import PROFILE_WRITE_LOCK, load_profile, section_keys
from spyglass_service.radar.source_reasons import ReasonCode, reason_from_text

logger = logging.getLogger(__name__)

PAGE = "sources"
# How long one check of a feed may take, and one search of a site for its feeds, in seconds.
FEED_LIMIT = 25.0
FIND_LIMIT = 45.0
# Who speaks in a source (the five kinds of `source_ties.SOURCE_KINDS`, which a test keeps in step).
KindName = Literal["authorities", "organisations", "research", "news", "voices"]
# The most areas one source is tied to: the limit of the shared function that stores a tie.
MAX_TIED_AREAS = source_ties.MAX_AREA_KEYS


class _Input(BaseModel):
    """Base of every input: unknown fields are an error, so a misspelt field is noticed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class UrlInput(_Input):
    """The address of a feed or of a page that has one."""

    url: str = Field(min_length=1, max_length=2048)


class FindInput(UrlInput):
    """A page address; `deep` also tries the usual feed addresses and the page's section links."""

    deep: bool = False


class AddInput(UrlInput):
    """A feed address and, optionally, the name to show for it, what it is for and who speaks in it.

    `areas` ties it to areas by their keys; `general` makes it serve every area; neither leaves it
    not yet assigned. `kind` is one of the five kinds.
    """

    name: str | None = Field(default=None, min_length=1, max_length=200)
    areas: list[AreaKey] | None = Field(default=None, max_length=MAX_TIED_AREAS)
    general: bool | None = None
    kind: KindName | None = None


class FeedIdInput(_Input):
    """A feed, by its number."""

    id: int = Field(ge=1, le=MAX_ID)


class EnabledInput(FeedIdInput):
    """A feed and whether it is on."""

    enabled: bool


class RenameInput(FeedIdInput):
    """A feed and its new name."""

    name: str = Field(min_length=1, max_length=200)


def feed_dict(feed: Feed) -> dict:
    """The part of a feed row an agent needs: number, name, address, format (`kind`), switch, last
    outcome, what it is for (`areas`, `general`) and who speaks in it (`source_kind`)."""
    keys, general = source_ties.read_areas(feed.areas, builtin=feed.kind in feed_registry.BUILTIN_SOURCES)
    return {"id": feed.id, "name": feed.name, "feed_url": feed.feed_url, "kind": feed.kind,
            "enabled": feed.enabled, "last_fetch_status": feed.last_fetch_status,
            "last_error": feed.last_error, "areas": keys, "general": general,
            "source_kind": feed.source_kind}


def checked_tie(session: Session, args: AddInput) -> str | None:
    """The `areas` text to store for a new feed, or None for not yet assigned; a plain refusal otherwise."""
    try:
        return source_ties.validate_assignment(session, areas=args.areas, general=args.general)
    except FollowingError as exc:
        raise ActionError(str(exc)) from exc


def _read_feed(url: str) -> dict:
    """Fetch one feed with a throwaway reader; returns {title, items, newest} or raises NotAFeedError.

    The reader is the one the live collector uses, with the same guard on addresses, so a feed that
    passes here is a feed that collects.
    """
    from reader import ReaderError, make_reader  # noqa: PLC0415 -- the library is only needed here

    if not is_web_feed_address(url):
        raise NotAFeedError(url, "local_file")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        try:
            with make_reader(f"{folder}/check.db") as reader:
                use_browser_user_agent(reader)
                reader.add_feed(url)
                reader.update_feeds(workers=1)
                feed = reader.get_feed(url)
                failure = getattr(feed, "last_exception", None)
                if failure is not None:
                    detail = f"{getattr(failure, 'value_str', '')}\n{getattr(failure, 'traceback_str', '')}"
                    kind, reason = classify_feed_error(detail)
                    # The shared reason is read from the failure's own text only: a traceback names
                    # modules such as ssl.py that would make every failure look like a certificate one.
                    own = f"{getattr(failure, 'type_name', '')}: {getattr(failure, 'value_str', '')}"
                    raise NotAFeedError(url, kind, reason, detail=own)
                entries = list(reader.get_entries(feed=url))
                title = getattr(feed, "title", None) or feed_registry._host_from_url(url)
        except (ReaderError, OSError) as exc:
            raise NotAFeedError(url) from exc
    stamps = [e.published or e.updated for e in entries if (e.published or e.updated)]
    newest = max(stamps).isoformat() if stamps else None
    return {"title": title, "items": len(entries), "newest": newest}


def _probe(url: str) -> tuple[str, str, str]:
    """(resolved address, title, kind) of a feed that parses; raises NotAFeedError. Changes nothing."""
    from pathlib import Path  # noqa: PLC0415

    if not is_web_feed_address(url):
        raise NotAFeedError(url, "local_file")
    resolved = resolve_feed_url(url)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        title, kind = feed_registry._validate_feed(resolved, Path(folder) / "check.db")
    return resolved, title, kind


def _discover(url: str, deep: bool, registry_urls: set[str]) -> Any:
    """Look on a page for feeds (the same search the page's address runs), through a guarded client.

    The client checks every redirect hop and every resolved address, so a public page that sends
    the search to this computer or a private network is refused. A refusal is reported as one, not as
    a site that could not be reached.
    """
    client = netguard.page_client(timeout=httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0))
    try:
        found = discover(url, 1 if deep else 0, registry_urls=registry_urls, client=client)
        if not found.candidates and netguard.was_blocked(client):
            # The search remembers its answer for a minute; a refusal must not be remembered as "unreachable".
            feed_discovery._CACHE.pop((url, 1 if deep else 0), None)
            return DiscoverResult(reason=PRIVATE, reason_code="private_address")
        return found
    finally:
        client.close()


def _find(ctx: ActionContext, args: FindInput) -> dict:
    """Candidates for the feeds of a page; an empty list comes with the reason, as the page shows it."""
    if why := refusal(args.url):
        return {"candidates": [], "reason": why, "reason_code": "blocked"}
    with ctx.session() as session:
        known = {f.feed_url for f in session.exec(select(Feed)).all()}
    try:
        found = run_within(FIND_LIMIT, _discover, args.url, args.deep, known)
    except ActionError:
        return {"candidates": [], "reason": TIMEOUT_SENTENCE, "reason_code": "timeout"}
    return {"candidates": [{"feed_url": c.feed_url, "name": c.name, "kind": c.kind,
                            "already_subscribed": c.already_subscribed} for c in found.candidates],
            "reason": found.reason, "reason_code": found.reason_code}


# The shared reason of a feed failure by its kind, when its own text names no cause.
_KIND_REASONS: dict[str, ReasonCode] = {"blocked": "refused", "unreachable": "no_answer",
                                        "not_a_feed": "not_a_feed", "local_file": "other"}


def feed_failure_reason(exc: NotAFeedError) -> ReasonCode:
    """The shared reason of a failed feed read: from the reader's own text, else from its kind."""
    code = reason_from_text(exc.detail)
    if code == "other":
        return _KIND_REASONS.get(exc.kind, "other")
    return code


def _resolve_and_read(url: str) -> tuple[str, dict]:
    """(the feed address an address resolves to, what reading that feed found); raises NotAFeedError."""
    resolved = resolve_feed_url(url)
    return resolved, _read_feed(resolved)


def _test(ctx: ActionContext, args: UrlInput) -> dict:
    """Whether an address is a working feed, with the feed address it resolves to, its title, how
    many items it holds and the newest date."""
    failure = {"works": False, "title": None, "items": 0, "newest": None, "reason": None, "reason_code": None}
    if why := refusal(args.url):
        return {**failure, "reason": why, "reason_code": "other"}
    try:
        resolved, read = run_within(FEED_LIMIT, _resolve_and_read, args.url)
    except ActionError as exc:
        return {**failure, "reason": str(exc), "reason_code": "no_answer"}
    except NotAFeedError as exc:
        return {**failure, "reason": exc.reason, "reason_code": feed_failure_reason(exc)}
    except Exception as exc:  # noqa: BLE001 -- a check never takes the assistant down
        logger.exception("feed test failed for %s", args.url)
        return {**failure, "reason": "That address could not be read as a feed.",
                "reason_code": reason_from_text(f"{type(exc).__name__}: {exc}")}
    return {"works": True, "feed_url": resolved, "title": read["title"], "items": read["items"],
            "newest": read["newest"], "reason": None}


def _add(ctx: ActionContext, args: AddInput) -> dict:
    """Check the address once, under the time limit, and add the feed built from that check.

    The row is made from the result of the one checked fetch (no second fetch that could stall or
    disagree); a feed that is already followed is left as it is. Its areas and kind are checked
    before anything is fetched, and the areas again, under the profile's lock, when the row is
    written, so an area removed during the fetch is never stored.
    """
    if why := refusal(args.url):
        raise ActionError(why)
    with ctx.session() as session:
        checked_tie(session, args)
    try:
        resolved, title, kind = run_within(FEED_LIMIT, _probe, args.url)
    except NotAFeedError as exc:
        raise ActionError(exc.reason) from exc
    except ActionError:
        raise
    except Exception as exc:  # noqa: BLE001 -- a check never takes the assistant down
        logger.exception("feed check failed for %s", args.url)
        raise ActionError("That address could not be read as a feed.") from exc
    with PROFILE_WRITE_LOCK, ctx.session() as session:
        existing = session.exec(select(Feed).where(Feed.feed_url == resolved)).first()
        if existing is not None:
            return _known_feed(session, existing, args)
        tie = checked_tie(session, args)
        # The same row `add_feed` makes after its own check: a given name is kept over later title checks.
        given = (args.name or "").strip()
        feed = Feed(feed_url=resolved, name=given or title, kind=kind, added_via="manual", enabled=True,
                    name_overridden=bool(given), areas=tie, source_kind=args.kind)
        session.add(feed)
        session.commit()
        session.refresh(feed)
        return {**feed_dict(feed), "added": True, "label": "Added the feed", "detail": feed.name}


def _added_tie(session: Session, feed: Feed, args: AddInput) -> tuple[list[str] | None, bool | None]:
    """(areas, general) to store on a known feed so that it only gains: None for no change.

    Given areas are added to the stored ones (stale keys dropped); a general source stays general;
    general is set only on a source that has no area yet; nothing is ever taken away.
    """
    keys, general = source_ties.read_areas(feed.areas, builtin=feed.kind in feed_registry.BUILTIN_SOURCES)
    if general:
        return None, None
    if args.general and not keys:
        return None, True
    if args.areas:
        known = section_keys(load_profile(session))
        merged = list(dict.fromkeys([k for k in keys if k in known] + list(args.areas)))
        return (merged, None) if merged != keys else (None, None)
    return None, None


def _known_feed(session: Session, feed: Feed, args: AddInput) -> dict:
    """The answer for a feed that is already in the list: its name stays, and it only gains.

    Given areas are added to its areas and a kind is set only where none is set; stored areas,
    general and a kind the reader set are never replaced or dropped. Replacing what a source is for
    is done with `sources_set_areas` (a removal goes through a proposal), or by the reader on the page.
    """
    areas, general = _added_tie(session, feed, args)
    kind = args.kind if args.kind is not None and feed.source_kind is None else None
    if areas is None and general is None and kind is None:
        return {**feed_dict(feed), "added": False, "label": "That feed was already added",
                "detail": feed.name}
    try:
        feed = source_ties.update_source(session, feed.id, areas=areas, general=general, kind=kind,
                                         kind_given=kind is not None)
    except FollowingError as exc:
        raise ActionError(str(exc)) from exc
    return {**feed_dict(feed), "added": False,
            "label": "That feed was already added; the areas or the kind it lacked were added",
            "detail": feed.name}


def _no_feed() -> ActionError:
    """The error for a feed number that does not exist."""
    return ActionError("There is no feed with that number.")


def _set_enabled(ctx: ActionContext, args: EnabledInput) -> dict:
    """Switch a feed on or off (off keeps its items but stops showing them)."""
    with ctx.session() as session:
        feed = update_feed(session, args.id, enabled=args.enabled)
        if feed is None:
            raise _no_feed()
        return {**feed_dict(feed), "label": "Turned the feed on" if args.enabled else "Turned the feed off",
                "detail": feed.name}


def _rename(ctx: ActionContext, args: RenameInput) -> dict:
    """Give a feed a name of the reader's choice, which later title checks do not overwrite."""
    with ctx.session() as session:
        feed = update_feed(session, args.id, name=args.name)
        if feed is None:
            raise _no_feed()
        return {**feed_dict(feed), "label": "Renamed the feed", "detail": feed.name}


def _remove(ctx: ActionContext, args: FeedIdInput) -> dict:
    """Remove a feed and everything collected from it."""
    with ctx.session() as session:
        feed = get_feed(session, args.id)
        name = feed.name if feed else None
    if name is None:
        raise _no_feed()
    state = getattr(ctx.app_state, "service_state", None)
    index = state.ensure_index() if state is not None else None
    removed = remove_feed_with_items(ctx.engine, ctx.settings, args.id, index=index)
    return {"removed": args.id, "cards_removed": removed or 0, "label": "Removed the feed", "detail": name}


register(Action("sources_find_feed", PAGE,
                "Look on a web page for the feeds it offers. A site that blocks automated visits returns no "
                "candidates and says so; then ask the reader for the feed address.",
                FindInput, False, _find))
register(Action("sources_test_feed", PAGE,
                "Test whether an address is a working feed; answers works, the feed address it resolves "
                "to (feed_url), title, items, newest and a reason.",
                UrlInput, False, _test))
register(Action("sources_add_feed", PAGE,
                "Add a feed by its address, after checking that it works; optionally with its name, the "
                "areas it is for (their keys) or general, and its kind.", AddInput, True, _add))
register(Action("sources_set_feed_enabled", PAGE, "Switch a feed on or off.", EnabledInput, True, _set_enabled))
register(Action("sources_rename_feed", PAGE, "Rename a feed.", RenameInput, True, _rename))
register(Action("sources_remove_feed", PAGE, "Remove a feed and every item collected from it.",
                FeedIdInput, True, _remove))
