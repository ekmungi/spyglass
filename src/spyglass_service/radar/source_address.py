"""Change a source's address: the new address is read first, and saved only when it reads as the same
type of source.

A feed stays a feed and a page source stays a page source: Spyglass stores each story once per type
of reader, so turning one into the other in place would bring the same articles again as new
stories. A refused change stores nothing and says why in one plain sentence. A saved change keeps
the row's name, kind, areas and switch, moves the stories it already brought to the new address
(they keep counting under the row), moves the feed reader's own entry, and counts as a passing test.
"""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from sqlmodel import Session, select

from spyglass_service.feed_http import PAGE_KIND, is_web_feed_address, use_browser_user_agent
from spyglass_service.feed_registry import BUILTIN_SOURCES
from spyglass_service.models import Feed, Item
from spyglass_service.radar import source_test
from spyglass_service.radar.following_errors import FollowingError, SourceNotFound
from spyglass_service.radar.page_links import link_key
from spyglass_service.radar.page_sources import NOT_ON_THE_WEB, is_page
from spyglass_service.radar.page_state import PageState, load_state, save_state
from spyglass_service.radar.source_reasons import reason_phrase
from spyglass_service.radar.source_ties import GENERAL, read_areas

logger = logging.getLogger(__name__)

RefusalCode = Literal["unchanged", "duplicate", "type_change", "not_read", "not_allowed"]

UNCHANGED = "That is the address this source already has."
FEED_IS_PAGE = ("That address is a web page, not a feed. A feed cannot become a page source in place; "
                "Try fixes can follow the page as a new page source.")
PAGE_IS_FEED = ("That address is a feed, not a web page. A page source cannot become a feed in place; "
                "add the feed from Add source.")
ONLY_FEEDS = "Only a feed can be followed as a page source."


class AddressRefused(FollowingError):
    """An address change was refused; the message is the plain sentence the page shows.

    `code` says why; `other_id` is the source that already uses the address, for a duplicate.
    """

    def __init__(self, message: str, code: RefusalCode, other_id: int | None = None) -> None:
        super().__init__(message)
        self.code: RefusalCode = code
        self.other_id = other_id


def _source(session: Session, feed_id: int) -> Feed:
    """The source with this id, or SourceNotFound."""
    feed = session.get(Feed, feed_id)
    if feed is None:
        raise SourceNotFound("That source does not exist.")
    return feed


def _check_allowed(address: str) -> None:
    """Refuse an address that is not on the web, or on this computer or a private network; a name
    that could not be looked up is refused as a site that did not answer."""
    if not is_web_feed_address(address):
        raise AddressRefused(NOT_ON_THE_WEB, "not_allowed")
    refused = source_test.address_refusal(address)
    if refused is not None:
        code, why = refused
        if code == "no_answer":
            raise AddressRefused(f"Nothing was saved, because the new address could not be read: "
                                 f"{reason_phrase(code)}.", "not_read")
        raise AddressRefused(why, "not_allowed")


def _refuse_taken(session: Session, feed: Feed, address: str) -> None:
    """Refuse an address that another source uses, compared in one spelling (scheme, www, closing slash)."""
    key = link_key(address)
    for other in session.exec(select(Feed)).all():
        if other.id != feed.id and link_key(other.feed_url) == key:
            raise AddressRefused(f"That address is already followed as {other.name}.", "duplicate", other.id)


def _refuse_unchanged(feed: Feed, address: str) -> None:
    """Refuse the very address the source already has. Another spelling of it (https for http, www or
    none) is a real change: the old spelling may be the one that stopped working."""
    if address.strip() == feed.feed_url.strip():
        raise AddressRefused(UNCHANGED, "unchanged")


def _not_read(result: source_test.SourceTestResult) -> AddressRefused:
    """The refusal of an address that could not be read."""
    why = reason_phrase(result.reason_code or "other")
    return AddressRefused(f"Nothing was saved, because the new address could not be read: {why}.", "not_read")


def _read_as_own_type(feed: Feed, address: str) -> source_test.SourceTestResult:
    """Read the new address as the source's own type; an address of the other type is refused as such."""
    page = is_page(feed)
    result = source_test.test_address(address, expect="page" if page else "feed")
    if result.works:
        return result
    if result.reason_code == "not_a_feed":
        other = source_test.test_address(address, expect="feed" if page else "page")
        if other.works:
            raise AddressRefused(PAGE_IS_FEED if page else FEED_IS_PAGE, "type_change")
    raise _not_read(result)


def _move_stories(session: Session, old: str, new: str) -> None:
    """Rewrite the stored source address of the stories a source brought, so they keep counting under it."""
    for item in session.exec(select(Item).where(Item.feed_url == old)).all():
        item.feed_url = new
        session.add(item)


def _move_reader_entry(reader_path: Path, old: str, new: str) -> None:
    """Move a feed's entry in the feed reader's own list, so its stories are not read again as new.

    The entries keep their ids under the new address. When the reader already holds the new
    address, the old entry is dropped instead; the collector also ignores any story still filed
    under an address no switched-on source has.
    """
    if not reader_path.exists():
        return
    from reader import FeedExistsError, FeedNotFoundError, make_reader  # noqa: PLC0415 -- only needed here

    with make_reader(str(reader_path)) as reader:
        use_browser_user_agent(reader)  # every reader carries the address guard
        try:
            reader.change_feed_url(old, new)
        except FeedNotFoundError:
            pass
        except FeedExistsError:
            reader.delete_feed(old, missing_ok=True)


def _save(session: Session, feed: Feed, result: source_test.SourceTestResult, reader_path: Path) -> Feed:
    """Store the new address the test resolved, move what hangs on the old one and keep the test."""
    old, new, now = feed.feed_url, result.feed_url or feed.feed_url, datetime.now(UTC)
    page = is_page(feed)
    kept = load_state(session, feed.id) if page else None  # type: ignore[arg-type]
    _move_stories(session, old, new)
    if not page:
        feed.kind = result.kind or feed.kind
    # The old address's collection outcome does not describe the new one; the next collection writes it.
    feed.feed_url, feed.last_fetch_status, feed.last_error = new, None, None
    feed.updated_at = now
    session.add(feed)
    if page:  # the link pattern is learned again from the new page; the articles already met stay met
        save_state(session, feed.id, PageState(  # type: ignore[arg-type]  -- commits every change above
            depth=result.depth or (kept.depth if kept else 1), seen=kept.seen if kept else (),
            first_done=bool(kept and kept.first_done)))
    else:
        session.commit()
        try:
            _move_reader_entry(reader_path, old, new)
        except Exception:  # noqa: BLE001 -- the collector ignores stories under an address no source has
            logger.warning("the feed reader's entry for %s was not moved", old[:200], exc_info=True)
    source_test.record_test(session, feed, result, now)
    return feed


def _convert_builtin(session: Session, feed: Feed, address: str) -> Feed:
    """Turn a built-in into an ordinary feed or page source at an address that reads as one.

    The row keeps its name, kind, areas and switch; a built-in's general tie (stored as null) is
    written out, because null means "not yet assigned" for an ordinary source. Its search words go,
    its built-in reader stops (it runs only while an entry of its kind exists), and its old stories
    stay in Spyglass but stop counting here. The built-in can be added again from Add source.
    """
    result = source_test.test_address(address, expect="any")
    if not result.works:
        raise _not_read(result)
    resolved = result.feed_url or address
    _refuse_taken(session, feed, resolved)
    keys, general = read_areas(feed.areas, builtin=True)
    now = datetime.now(UTC)
    feed.areas = json.dumps([GENERAL] if general else keys)
    feed.converted_from, feed.kind = feed.kind, result.kind or "rss"
    feed.feed_url, feed.search_text = resolved, ""
    feed.last_fetch_status, feed.last_error, feed.updated_at = None, None, now
    session.add(feed)
    if is_page(feed):
        save_state(session, feed.id, PageState(depth=result.depth or 1))  # type: ignore[arg-type]  -- commits
    else:
        session.commit()
    source_test.record_test(session, feed, result, now)
    return feed


def change_address(session: Session, feed_id: int, address: str, *, reader_path: Path) -> Feed:
    """Give a source a new address, after reading it through the guarded reader.

    Args:
        session: Active database session.
        feed_id: The source's number.
        address: The address the reader typed (spaces around it are ignored).
        reader_path: The feed reader's own database, whose entry for the feed moves with it.

    Returns:
        The changed row.

    Raises:
        AddressRefused: The address is not allowed, unchanged, already used, of the other type, or
            could not be read; nothing was saved.
        SourceNotFound: There is no such source.
    """
    feed = _source(session, feed_id)
    typed = address.strip()
    _check_allowed(typed)
    _refuse_unchanged(feed, typed)
    _refuse_taken(session, feed, typed)
    if feed.kind in BUILTIN_SOURCES:
        return _convert_builtin(session, feed, typed)
    result = _read_as_own_type(feed, typed)
    resolved = result.feed_url or typed
    _refuse_unchanged(feed, resolved)
    _refuse_taken(session, feed, resolved)
    return _save(session, feed, result, reader_path)


def _drop_reader_entry(reader_path: Path | None, address: str) -> None:
    """Remove a feed from the feed reader's own list, so a row that became a page source is not read as a feed.

    Left there, the reader would keep fetching the address and write its failure onto the row.
    """
    if reader_path is None or not reader_path.exists():
        return
    from reader import make_reader  # noqa: PLC0415 -- only needed here

    try:
        with make_reader(str(reader_path)) as reader:
            use_browser_user_agent(reader)  # every reader carries the address guard
            reader.delete_feed(address, missing_ok=True)
    except Exception:  # noqa: BLE001 -- the page collector writes the row's outcome on its next run
        logger.warning("the feed reader's entry for %s was not removed", address[:200], exc_info=True)


def _convert_to_page(session: Session, feed: Feed, result: source_test.SourceTestResult,
                     reader_path: Path | None) -> Feed:
    """Turn a feed into a page source in place, for a page at the feed's own address.

    The row keeps its name, kind, areas, switch and stories (moved to the page's spelling of the
    address); its link pattern is learned from the page, and the feed reader stops reading it.
    """
    old, new, now = feed.feed_url, result.feed_url or feed.feed_url, datetime.now(UTC)
    _move_stories(session, old, new)
    feed.kind, feed.feed_url = PAGE_KIND, new
    feed.last_fetch_status, feed.last_error, feed.updated_at = None, None, now
    session.add(feed)
    save_state(session, feed.id, PageState(depth=result.depth or 1))  # type: ignore[arg-type]  -- commits
    _drop_reader_entry(reader_path, old)
    source_test.record_test(session, feed, result, now)
    return feed


def follow_as_page(session: Session, feed_id: int, address: str, *, reader_path: Path | None = None) -> Feed:
    """Follow a failing feed's site as a page source.

    The page source gets the feed's name, kind and areas. Usually it is a new row and the feed is
    switched off; the feed and its stories stay until the reader removes it. When the page is at the
    feed's own address (in any spelling), one address holds one source, so the feed's row itself
    becomes the page source and keeps its stories (the reader was warned on the offer).

    Raises:
        AddressRefused: The source is not a feed, the address is not allowed or already used, or
            the page lists no articles; nothing was saved.
    """
    feed = _source(session, feed_id)
    if feed.kind in BUILTIN_SOURCES or is_page(feed):
        raise AddressRefused(ONLY_FEEDS, "not_allowed")
    typed = address.strip()
    _check_allowed(typed)
    result = source_test.test_address(typed, expect="page")
    if not result.works:
        raise _not_read(result)
    page_address = result.feed_url or typed
    _refuse_taken(session, feed, page_address)
    if link_key(page_address) == link_key(feed.feed_url):  # one source per address, in any spelling
        return _convert_to_page(session, feed, result, reader_path)
    now = datetime.now(UTC)
    page = Feed(feed_url=page_address, name=feed.name, name_overridden=True, kind=PAGE_KIND, added_via="manual",
                enabled=True, areas=feed.areas, source_kind=feed.source_kind,
                last_test_at=now.replace(tzinfo=None), last_test_status="ok")
    feed.enabled, feed.updated_at = False, now
    session.add(page)
    session.add(feed)
    session.commit()
    session.refresh(page)
    save_state(session, page.id, PageState(depth=result.depth or 1))  # type: ignore[arg-type]
    session.refresh(page)
    return page
