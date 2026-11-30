"""The collector of page sources: sites without a feed, followed by reading their listing page.

For each page source that is switched on, one plain request downloads the listing page and the
stored pattern picks the article links. An article the source has not met is new. One small
request per new article reads the title and the publication date from the article's own header.
The first collection after a source is added keeps only the articles of the last FIRST_DAYS days
and puts every other listed article on the seen list, so a new source brings something at once
without bringing the site's archive. No AI model reads a page, and the reading browser is never
started here: the fetch ladder that ends in it is not used.

An article is stored and remembered under its key (`page_links.link_key`), its address in one
spelling, so a site that starts writing its address differently does not bring its stories back.
"""

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine
from sqlmodel import Session, select

from spyglass_service.collectors.base import CollectedItem
from spyglass_service.config import Settings
from spyglass_service.ingest import store_items
from spyglass_service.models import Feed
from spyglass_service.radar import page_state
from spyglass_service.radar.capture_title import fetch_head
from spyglass_service.radar.converted_sources import drop_builtin_repeats
from spyglass_service.radar.page_header import ArticleHeader, header_of
from spyglass_service.radar.page_links import ArticleLink, article_links, find_depth, link_key
from spyglass_service.radar.page_sources import (
    ERROR_PREFIX,
    ITEM_SOURCE,
    NO_LIST,
    PAGE_KIND,
    Fetch,
    default_fetch,
)
from spyglass_service.radar.page_state import PageState, load_state, save_state
from spyglass_service.radar.sources._common import NotConfigured

logger = logging.getLogger(__name__)

# Days counted as recent at the first collection: enough to bring something, not the archive.
FIRST_DAYS = 14
# Article headers read at the first collection; the requests go to one site, one after another.
FIRST_LIMIT = 30
# New articles taken from one source in one later cycle; the rest wait for the next cycle.
CYCLE_LIMIT = 10
# Collections in a row without an article link before the source counts as failing. One empty
# download can be a passing fault of the site.
EMPTY_RUNS_BEFORE_FAILING = 2
# Longest title stored for a story.
MAX_TITLE = 500

# Reads the start of one article page as text, or None when it cannot be read.
ReadHead = Callable[[str], str | None]


def _record(engine: Engine, feed_id: int, error: str | None, now: datetime) -> None:
    """Write the outcome of one collection onto the source's row; a removed source is skipped."""
    with Session(engine) as session:
        row = session.get(Feed, feed_id)
        if row is None:
            return
        row.last_fetch_status = "error" if error else "ok"
        row.last_error = f"{ERROR_PREFIX}{error}" if error else None
        if not error:
            row.last_fetch_at = now
        row.updated_at = now
        session.add(row)
        session.commit()


def _still_followed(engine: Engine, feed_id: int) -> bool:
    """True while the source's row exists; the reader may remove a source while it is read."""
    with Session(engine) as session:
        return session.get(Feed, feed_id) is not None


def _header(read_head: ReadHead, address: str) -> ArticleHeader:
    """The header of one article; a page that cannot be read at all gives an empty header.

    The page comes from outside, so nothing it contains may stop the source: without this, one
    article that breaks the reading would be tried again, and fail again, in every cycle.
    """
    try:
        return header_of(read_head(address))
    except Exception:  # noqa: BLE001 -- one article must never stop its source
        logger.warning("the header of %s could not be read", address[:200], exc_info=True)
        return ArticleHeader(title=None, published=None)


def _story(feed: Feed, link: ArticleLink, header: ArticleHeader, published: datetime) -> CollectedItem:
    """An article as a story of the source: the header's title, or the link text without one."""
    return CollectedItem(source=ITEM_SOURCE, external_id=link.key,
                         title=(header.title or link.text)[:MAX_TITLE], url=link.address,
                         published_at=published, origin=feed.name, feed_url=feed.feed_url)


def _later_items(feed: Feed, links: list[ArticleLink], read_head: ReadHead,
                 now: datetime) -> list[CollectedItem]:
    """New articles as stories; an article without a readable date gets the time of collection."""
    items = []
    for link in links:
        header = _header(read_head, link.address)
        items.append(_story(feed, link, header, header.published or now))
    return items


def _first_items(feed: Feed, links: list[ArticleLink], read_head: ReadHead,
                 now: datetime) -> list[CollectedItem]:
    """The recent articles of a newly added source; an article without a readable date is not one."""
    cutoff = now - timedelta(days=FIRST_DAYS)
    items = []
    for link in links[:FIRST_LIMIT]:
        header = _header(read_head, link.address)
        if header.published is not None and header.published >= cutoff:
            items.append(_story(feed, link, header, header.published))
    return items


def _merged_seen(seen: tuple[str, ...], listed: list[str], taken: set[str]) -> tuple[str, ...]:
    """The seen list after a collection: its history, then every listed article it has met.

    The listed articles stand last and are always kept, so the limit of the list only ever drops
    articles the page no longer lists. An article that is listed but was not taken in this cycle
    stays off the list and waits for the next one.
    """
    met = set(seen) | taken
    current = [key for key in listed if key in met]
    kept = set(current)
    history = [key for key in seen if key not in kept]
    room = max(0, page_state.SEEN_LIMIT - len(current))
    return (*(history[len(history) - room:] if room else ()), *current)


def collect_one(engine: Engine, feed: Feed, *, fetch: Fetch, read_head: ReadHead, now: datetime) -> int:
    """Read one page source once; returns the number of new stories stored.

    A failed download is written on the source's row and changes nothing it remembers.
    """
    outcome = fetch(feed.feed_url)
    if outcome.reason_code is not None:
        _record(engine, feed.id, outcome.reason_code, now)
        return 0
    html, fetched = outcome.html or "", outcome.final_url or feed.feed_url
    with Session(engine) as session:
        state = load_state(session, feed.id)
    if state is None:
        # The remembered state is gone: derive the pattern again and treat this as a first collection.
        state = PageState(depth=find_depth(html, feed.feed_url, fetched) or 1)
    links = article_links(html, feed.feed_url, state.depth, fetched)
    if not links:
        empty = state.empty_runs + 1
        with Session(engine) as session:
            save_state(session, feed.id, replace(state, empty_runs=empty))
        _record(engine, feed.id, NO_LIST if empty >= EMPTY_RUNS_BEFORE_FAILING else None, now)
        return 0
    # A list written before articles had keys holds whole addresses; both are read as keys.
    seen = tuple(dict.fromkeys(link_key(entry) for entry in state.seen))
    if state.first_done:
        known = set(seen)
        taken = [link for link in links if link.key not in known][:CYCLE_LIMIT]
        items = _later_items(feed, taken, read_head, now)
    else:
        taken = links
        items = _first_items(feed, links, read_head, now)
    # Reading the headers takes a while; a source removed meanwhile gets no stories and no state.
    if not _still_followed(engine, feed.id):
        return 0
    if feed.converted_from:  # a former built-in: what its own reader stored is not stored again
        with Session(engine) as session:
            items = drop_builtin_repeats(session, items, {feed.feed_url: feed})
    stored = store_items(engine, items)
    merged = _merged_seen(seen, [link.key for link in links], {link.key for link in taken})
    with Session(engine) as session:
        save_state(session, feed.id, PageState(depth=state.depth, seen=merged, first_done=True))
    _record(engine, feed.id, None, now)
    return stored


def collect_pages(engine: Engine, settings: Settings, *, fetch: Fetch | None = None,
                  read_head: ReadHead | None = None, now: datetime | None = None) -> int:
    """Read every page source that is switched on; returns the number of new stories stored.

    One source that fails is written on its row and does not stop the others.

    Args:
        engine: Database engine.
        settings: Runtime settings (not read; every collector takes them).
        fetch: Replacement for the listing download (tests).
        read_head: Replacement for the article-header request (tests).
        now: Replacement for the current time (tests).

    Raises:
        NotConfigured: No page source is in the list, or every one is switched off.
    """
    with Session(engine) as session:
        feeds = list(session.exec(select(Feed).where(Feed.kind == PAGE_KIND, Feed.enabled == True)  # noqa: E712
                                  .order_by(Feed.id)).all())
        session.expunge_all()
    if not feeds:
        raise NotConfigured("no page is followed, or every one is switched off")
    when = now or datetime.now(UTC)
    new = 0
    for feed in feeds:
        try:
            new += collect_one(engine, feed, fetch=fetch or default_fetch,
                               read_head=read_head or fetch_head, now=when)
        except Exception:  # noqa: BLE001 -- one page must never stop the others
            logger.exception("page source %r could not be collected", feed.name)
            _record(engine, feed.id, "error", when)
    return new
