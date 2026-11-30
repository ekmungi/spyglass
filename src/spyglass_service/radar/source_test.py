"""Test now for every kind of source: one read through the guarded reader, with nothing stored.

A feed is read through the feed test the assistants and the add-source form use, a page source
through the page check, and a built-in through its own reader (Hacker News with its search words).
Every read runs under a time limit. A test stores no stories and writes no collection log row; its
outcome is kept on the source's own row by `record_test`, so the Following page can show the newer
of the last collection and the last test. `test_address` reads an address that is not stored yet,
for the fixes and the address change.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from sqlmodel import Session

from spyglass_service.feed_http import PAGE_KIND, is_web_feed_address
from spyglass_service.feed_registry import _YT_FEED_PATH, BUILTIN_READ_ADDRESS, BUILTIN_SOURCES, NotAFeedError
from spyglass_service.models import Feed
from spyglass_service.radar import netguard, page_sources
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.actions.addresses import PRIVATE, refusal
from spyglass_service.radar.actions.limits import TIMEOUT_SENTENCE, run_within
from spyglass_service.radar.actions.registry import ActionError
from spyglass_service.radar.page_header import page_name
from spyglass_service.radar.page_links import offer_for
from spyglass_service.radar.source_reasons import ReasonCode, reason_from_page_code, reason_from_text, reason_phrase
from spyglass_service.radar.sources import hackernews, hf_papers
from spyglass_service.radar.sources._common import HTTP_TIMEOUT

logger = logging.getLogger(__name__)

# What a feed read that broke in an unplanned way says; the exception's own text is never shown.
_UNREADABLE = "That address could not be read as a feed."
# Replaces a built-in reader's HTTP call (tests): (address, query parameters) -> response bytes.
FetchFn = hackernews.FetchFn


@dataclass(frozen=True)
class SourceTestResult:
    """The outcome of one read of a source or an address.

    `reason` is the reader's own plain sentence and `reason_code` the shared reason, both None when
    it works. `feed_url` is the address that was read (a feed's resolved address, a page's cleaned
    address); `kind` is the feed format ("rss", "youtube"), "page", or a built-in's kind. `depth`
    is the link pattern a page read learned, for a page source that saves its new address.
    """

    works: bool
    items: int
    newest_at: datetime | None
    reason_code: ReasonCode | None
    reason: str | None
    feed_url: str | None
    title: str | None
    kind: str | None
    depth: int | None = None


def _failed(code: ReasonCode, reason: str, kind: str | None = None) -> SourceTestResult:
    """A result that does not work, with its shared reason and its sentence."""
    return SourceTestResult(works=False, items=0, newest_at=None, reason_code=code, reason=reason,
                            feed_url=None, title=None, kind=kind)


def _aware(value: datetime | None) -> datetime | None:
    """A datetime with its zone; a naive one is taken as UTC."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _parse_time(text: str | None) -> datetime | None:
    """An ISO time from a feed read as an aware datetime, or None."""
    try:
        return _aware(datetime.fromisoformat(text)) if text else None
    except ValueError:
        return None


def address_refusal(address: str) -> tuple[ReasonCode, str] | None:
    """Why an address may not be read, as (shared reason, sentence), or None when it may.

    A name that could not be looked up is a site that did not answer (an expired domain, or this
    computer offline), not a private address: the guard refuses both, but only the second is a refusal.
    """
    why = refusal(address)
    if why is None:
        return None
    if why == PRIVATE and netguard.check_url(address) is netguard.Reach.UNRESOLVED:
        return "no_answer", netguard.UNREACHABLE
    return "other", why


def _feed_format(resolved: str) -> str:
    """The stored format of a feed at `resolved`, the way the feed registry names it."""
    return "youtube" if _YT_FEED_PATH in resolved else "rss"


def _read_feed_address(address: str, timeout: float) -> SourceTestResult:
    """Read an address as a feed, through the feed test's guarded reader, under `timeout` seconds."""
    if refused := address_refusal(address):
        return _failed(*refused)
    try:
        resolved, read = run_within(timeout, feed_actions._resolve_and_read, address)
    except ActionError:
        return _failed("no_answer", TIMEOUT_SENTENCE)
    except NotAFeedError as exc:
        return _failed(feed_actions.feed_failure_reason(exc), exc.reason)
    except Exception as exc:  # noqa: BLE001 -- a test never takes the page down
        logger.warning("feed test failed for %s", address[:200], exc_info=True)
        return _failed(reason_from_text(f"{type(exc).__name__}: {exc}"), _UNREADABLE)
    return SourceTestResult(works=True, items=int(read.get("items") or 0), newest_at=_parse_time(read.get("newest")),
                            reason_code=None, reason=None, feed_url=resolved, title=read.get("title"),
                            kind=_feed_format(resolved))


def _download_page(address: str) -> page_sources.FetchOutcome:
    """Download a listing page through the page check's guarded download (looked up at call time)."""
    return page_sources.default_fetch(address)


def _read_page_address(address: str, timeout: float) -> SourceTestResult:
    """Read an address as a listing page and apply the link rule; nothing is stored."""
    if not is_web_feed_address(address):
        return _failed("other", page_sources.NOT_ON_THE_WEB, PAGE_KIND)
    if refused := address_refusal(address):
        return _failed(*refused, PAGE_KIND)
    try:
        outcome = run_within(timeout, _download_page, address)
    except ActionError:
        return _failed("no_answer", TIMEOUT_SENTENCE, PAGE_KIND)
    if outcome.reason_code is not None:
        return _failed(reason_from_page_code(outcome.reason_code),
                       page_sources.failure_sentence(outcome.reason_code), PAGE_KIND)
    offer = offer_for(outcome.html or "", outcome.final_url or address)
    if offer is None:
        return _failed("not_a_feed", page_sources.NOT_A_LIST, PAGE_KIND)
    return SourceTestResult(works=True, items=offer.count, newest_at=None, reason_code=None, reason=None,
                            feed_url=offer.address, title=page_name(outcome.html), kind=PAGE_KIND, depth=offer.depth)


def _check_stored_page(session: Session, feed: Feed, timeout: float) -> SourceTestResult:
    """Read a stored page source once with its own pattern, the download within `timeout` seconds.

    Only the download runs in the time-limited helper thread; the stored pattern is applied here,
    so the database session is never used by a thread that may outlive the limit.
    """
    try:
        outcome = run_within(timeout, _download_page, feed.feed_url)
    except ActionError:
        return _failed("no_answer", TIMEOUT_SENTENCE, PAGE_KIND)
    read = page_sources.check_page(session, feed, fetch=lambda _address: outcome)
    code = None if read["works"] else reason_from_page_code(read.get("code"))
    return SourceTestResult(works=bool(read["works"]), items=int(read["items"]), newest_at=None, reason_code=code,
                            reason=read["reason"], feed_url=feed.feed_url, title=read.get("title"), kind=PAGE_KIND)


def _builtin_stories(kind: str, search: str | None, timeout: float, fetch: FetchFn | None) -> list[datetime | None]:
    """The publication times of what a built-in's reader finds now; nothing is stored."""
    if kind == "hacker_news":
        return [s["created"] for s in hackernews.fetch_stories(search=search, fetch=fetch, timeout=timeout)]
    return [p["published"] for p in hf_papers.fetch_papers(fetch=fetch, timeout=timeout)]


def _read_builtin(feed: Feed, timeout: float, fetch: FetchFn | None) -> SourceTestResult:
    """Read a built-in's service once through its own reader, under `timeout` seconds."""
    try:
        times = run_within(timeout, _builtin_stories, feed.kind, feed.search_text or None, timeout, fetch)
    except Exception as exc:  # noqa: BLE001 -- the collection logs a failure the same way
        code = reason_from_text(f"{type(exc).__name__}: {exc}")
        return _failed(code, f"The service could not be read: {reason_phrase(code)}.", feed.kind)
    stamps = [_aware(t) for t in times if t is not None]
    return SourceTestResult(works=True, items=len(times), newest_at=max(stamps) if stamps else None,
                            reason_code=None, reason=None, feed_url=BUILTIN_READ_ADDRESS.get(feed.kind),
                            title=None, kind=feed.kind)


def test_source(session: Session, feed: Feed, *, timeout: float = HTTP_TIMEOUT,
                fetch: FetchFn | None = None) -> SourceTestResult:
    """Read one stored source once and say whether it works; nothing stored changes.

    Args:
        session: Active database session (a page source's stored pattern is read from it).
        feed: The source's row.
        timeout: Seconds the read may take.
        fetch: Replacement for a built-in reader's HTTP call (tests).
    """
    if feed.kind in BUILTIN_SOURCES:
        return _read_builtin(feed, timeout, fetch)
    if page_sources.is_page(feed):
        return _check_stored_page(session, feed, timeout)
    return _read_feed_address(feed.feed_url, timeout)


def test_address(address: str, *, expect: Literal["feed", "page", "any"],
                 timeout: float = HTTP_TIMEOUT) -> SourceTestResult:
    """Read an address that is not stored yet, as a feed, a page, or a feed and else a page.

    "any" tries the feed first and the page only when the address is not a feed, so a site that did
    not answer is not read twice.
    """
    address = address.strip()
    if expect == "page":
        return _read_page_address(address, timeout)
    as_feed = _read_feed_address(address, timeout)
    if expect == "feed" or as_feed.works or as_feed.reason_code != "not_a_feed":
        return as_feed
    as_page = _read_page_address(address, timeout)
    return as_page if as_page.works else as_feed


def record_test(session: Session, feed: Feed, result: SourceTestResult, now: datetime) -> None:
    """Keep a test's outcome on the source's row: when, "ok" or "error", and the shared reason.

    Only the three test columns change; the collection's own outcome and `updated_at` stay.
    """
    stamp = now.astimezone(UTC).replace(tzinfo=None) if now.tzinfo else now
    feed.last_test_at = stamp
    feed.last_test_status = "ok" if result.works else "error"
    feed.last_test_reason = None if result.works else result.reason_code
    session.add(feed)
    session.commit()
    session.refresh(feed)


# The two readers are named test_*; they are not tests, and pytest must not collect them where imported.
test_source.__test__ = False  # type: ignore[attr-defined]
test_address.__test__ = False  # type: ignore[attr-defined]
