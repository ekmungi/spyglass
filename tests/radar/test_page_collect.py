"""Collecting page sources: the first collection, later collections, limits and failures."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlmodel import Session, select

from spyglass_service.collectors.factory import build_collectors
from spyglass_service.feed_discovery import FetchOutcome
from spyglass_service.models import Feed, Item, Tombstone
from spyglass_service.radar import netguard, sources
from spyglass_service.radar.page_sources import ITEM_SOURCE, add_page_source
from spyglass_service.radar.page_state import PageState, delete_state, load_state, save_state
from spyglass_service.radar.sources._common import NotConfigured
from spyglass_service.radar.sources.pages import (
    CYCLE_LIMIT,
    EMPTY_RUNS_BEFORE_FAILING,
    FIRST_DAYS,
    FIRST_LIMIT,
    collect_pages,
)

from .page_support import NOW, PAGE, address, article, fetch_of, heads_of, key, listing
from .test_sources_support import all_items, make_engine, make_settings

SLUGS = ("new-one", "new-two", "old-one", "undated")
HEADS = {
    address("new-one"): article("The first new study", (NOW - timedelta(days=2)).isoformat()),
    address("new-two"): article("The second new study", (NOW - timedelta(days=FIRST_DAYS - 1)).isoformat()),
    address("old-one"): article("An old study", (NOW - timedelta(days=FIRST_DAYS + 1)).isoformat()),
    address("undated"): article("A study without a date"),
}


@pytest.fixture
def engine(tmp_path):
    """A fresh database."""
    return make_engine(tmp_path)


def _add(engine, slugs=SLUGS, page: str = PAGE, name: str | None = None) -> int:
    """Follow the listing page with the given articles; returns the source's number."""
    with Session(engine) as session:
        return add_page_source(session, page, name=name, fetch=fetch_of({page: listing(*slugs)})).id


def _collect(engine, pages: dict, heads: dict, calls: list[str] | None = None, now=NOW) -> int:
    """One collection with the listing pages and article pages given."""
    return collect_pages(engine, make_settings(), fetch=fetch_of(pages),
                         read_head=heads_of(heads, calls), now=now)


def _feed(engine, feed_id: int) -> Feed:
    """The stored row of a source."""
    with Session(engine) as session:
        return session.get(Feed, feed_id)


def _state(engine, feed_id: int) -> PageState | None:
    """The stored state of a source."""
    with Session(engine) as session:
        return load_state(session, feed_id)


def test_the_numbers_are_the_ones_of_the_design():
    assert (FIRST_DAYS, FIRST_LIMIT, CYCLE_LIMIT, EMPTY_RUNS_BEFORE_FAILING) == (14, 30, 10, 2)


def test_the_first_collection_keeps_only_the_recent_articles(engine):
    feed_id = _add(engine)
    assert _collect(engine, {PAGE: listing(*SLUGS)}, HEADS) == 2
    stored = {item.external_id: item for item in all_items(engine, ITEM_SOURCE)}
    assert set(stored) == {key("new-one"), key("new-two")}
    one = stored[key("new-one")]
    assert (one.title, one.url, one.feed_url, one.origin) == (
        "The first new study", address("new-one"), PAGE, "Example Research")
    assert one.published_at.replace(tzinfo=None) == (NOW - timedelta(days=2)).replace(tzinfo=None)
    state = _state(engine, feed_id)
    assert set(state.seen) == {key(slug) for slug in SLUGS}
    assert state.first_done is True and state.empty_runs == 0
    row = _feed(engine, feed_id)
    assert (row.last_fetch_status, row.last_error) == ("ok", None)
    assert row.last_fetch_at is not None


def test_the_first_collection_reads_at_most_thirty_articles(engine):
    slugs = tuple(f"study-{n:02d}" for n in range(FIRST_LIMIT + 6))
    heads = {address(slug): article(slug, (NOW - timedelta(days=1)).isoformat()) for slug in slugs}
    feed_id = _add(engine, slugs)
    calls: list[str] = []
    assert _collect(engine, {PAGE: listing(*slugs)}, heads, calls) == FIRST_LIMIT
    assert calls == [address(slug) for slug in slugs[:FIRST_LIMIT]]
    assert len(_state(engine, feed_id).seen) == len(slugs)


def test_a_later_collection_stores_only_the_new_key(engine):
    _add(engine)
    _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)
    calls: list[str] = []
    heads = {**HEADS, address("brand-new"): article("Brand new", "2020-01-01")}
    assert _collect(engine, {PAGE: listing("brand-new", *SLUGS)}, heads, calls) == 1
    assert calls == [address("brand-new")]
    newest = [item for item in all_items(engine, ITEM_SOURCE) if item.external_id == key("brand-new")]
    assert newest[0].title == "Brand new"
    assert _collect(engine, {PAGE: listing("brand-new", *SLUGS)}, heads) == 0


def test_a_new_article_without_a_readable_header_is_stored_with_the_link_text_and_the_time(engine):
    _add(engine)
    _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)
    pages = {PAGE: listing("no-header", "unreachable", *SLUGS)}
    assert _collect(engine, pages, {**HEADS, address("no-header"): article()}) == 2
    stored = {item.external_id: item for item in all_items(engine, ITEM_SOURCE)}
    for slug in ("no-header", "unreachable"):
        item = stored[key(slug)]
        assert item.title == f"Link to {slug}"
        assert item.published_at.replace(tzinfo=None) == NOW.replace(tzinfo=None)


def test_a_deleted_story_does_not_return(engine):
    feed_id = _add(engine)
    _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)
    with Session(engine) as session:
        gone = session.exec(select(Item).where(Item.external_id == key("new-one"))).one()
        session.add(Tombstone(source=gone.source, external_id=gone.external_id))
        session.delete(gone)
        session.commit()
        # Even with an emptied seen list the deleted story stays out.
        save_state(session, feed_id, PageState(depth=1, first_done=True))
    assert _collect(engine, {PAGE: listing("new-one")}, HEADS) == 0
    assert key("new-one") not in {item.external_id for item in all_items(engine, ITEM_SOURCE)}


def test_at_most_ten_new_articles_are_taken_in_one_cycle(engine):
    feed_id = _add(engine)
    _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)
    fresh = tuple(f"burst-{n:02d}" for n in range(CYCLE_LIMIT + 5))
    pages = {PAGE: listing(*fresh, *SLUGS)}
    calls: list[str] = []
    assert _collect(engine, pages, {}, calls) == CYCLE_LIMIT
    assert calls == [address(slug) for slug in fresh[:CYCLE_LIMIT]]
    assert key(fresh[-1]) not in _state(engine, feed_id).seen
    assert _collect(engine, pages, {}) == 5
    assert _collect(engine, pages, {}) == 0


def test_two_empty_collections_make_the_source_failing_and_one_does_not(engine):
    feed_id = _add(engine)
    _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)
    assert _collect(engine, {PAGE: listing()}, HEADS) == 0
    assert _feed(engine, feed_id).last_fetch_status == "ok"
    assert _state(engine, feed_id).empty_runs == 1
    _collect(engine, {PAGE: listing()}, HEADS)
    row = _feed(engine, feed_id)
    assert (row.last_fetch_status, row.last_error) == ("error", "page:no_list")
    # The list comes back: the source works again and the count starts over.
    _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)
    assert _feed(engine, feed_id).last_fetch_status == "ok"
    assert _state(engine, feed_id).empty_runs == 0


def test_a_failed_download_is_recorded_with_its_reason_and_changes_no_state(engine):
    feed_id = _add(engine)
    _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)
    before = _state(engine, feed_id)
    assert _collect(engine, {}, HEADS) == 0
    row = _feed(engine, feed_id)
    assert (row.last_fetch_status, row.last_error) == ("error", "page:blocked")
    assert _state(engine, feed_id) == before


def test_no_page_source_switched_on_means_not_configured(engine):
    with pytest.raises(NotConfigured):
        _collect(engine, {}, {})
    feed_id = _add(engine)
    with Session(engine) as session:
        row = session.get(Feed, feed_id)
        row.enabled = False
        session.add(row)
        session.commit()
    with pytest.raises(NotConfigured):
        _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)
    assert all_items(engine, ITEM_SOURCE) == []


def test_one_page_that_breaks_does_not_stop_the_next(engine):
    other = "https://blog.example.net/posts"
    first = _add(engine, name="A first")
    second_slugs = ("p1", "p2", "p3")
    with Session(engine) as session:
        html = "".join(f'<a href="/posts/{slug}">{slug}</a>' for slug in second_slugs)
        second = add_page_source(session, other, name="B second", fetch=fetch_of({other: html})).id

    def fetch(url: str):
        if url == PAGE:
            raise RuntimeError("boom")
        return fetch_of({other: html})(url)

    heads = {f"{other}/{slug}": article(slug, NOW.isoformat()) for slug in second_slugs}
    assert collect_pages(engine, make_settings(), fetch=fetch, read_head=heads_of(heads), now=NOW) == 3
    assert (_feed(engine, first).last_fetch_status, _feed(engine, first).last_error) == ("error", "page:error")
    assert _feed(engine, second).last_fetch_status == "ok"


def test_a_source_whose_document_is_missing_derives_the_pattern_and_starts_over(engine):
    feed_id = _add(engine)
    with Session(engine) as session:
        delete_state(session, feed_id)
    assert _collect(engine, {PAGE: listing(*SLUGS)}, HEADS) == 2
    assert _state(engine, feed_id) == PageState(
        depth=1, seen=tuple(key(slug) for slug in SLUGS), first_done=True)


def test_the_feed_reader_never_receives_a_page_source(engine, tmp_path):
    _add(engine)
    assert build_collectors(make_settings(data_dir=tmp_path, raindrop_token=None), engine) == []


def test_the_cycle_runs_the_page_collector_and_logs_it(engine, monkeypatch):
    assert "pages" in sources.COLLECTORS
    _add(engine)
    monkeypatch.setattr("spyglass_service.radar.sources.pages.default_fetch", fetch_of({PAGE: listing(*SLUGS)}))
    monkeypatch.setattr("spyglass_service.radar.sources.pages.fetch_head", heads_of(
        # The whole cycle reads the real clock, so a fixed date would grow too old for the first read.
        {url: article("Fresh", datetime.now(UTC).isoformat()) for url in HEADS}))
    quiet = {key: (lambda e, s: (0, "0 new")) for key in sources.COLLECTORS if key != "pages"}
    counts = sources.collect_all(engine, make_settings(), runners=quiet)
    assert counts["pages"] == len(all_items(engine, ITEM_SOURCE)) > 0


def test_page_reading_uses_plain_requests_and_never_the_reading_browser(engine, monkeypatch):
    def no_browser(*args, **kwargs):
        raise AssertionError("the reading browser was started")

    monkeypatch.setattr("spyglass_service.fetch_rungs.make_browser_rung", no_browser)
    monkeypatch.setattr("spyglass_service.fetch_rungs.build_rungs", no_browser)
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        body = listing(*SLUGS) if str(request.url) == PAGE else HEADS[str(request.url)]
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=body)

    monkeypatch.setattr(netguard, "page_client", lambda **kw: netguard.guard_client(httpx.Client(
        transport=httpx.MockTransport(handler), follow_redirects=kw.get("follow_redirects", True))))
    with Session(engine) as session:
        add_page_source(session, PAGE)
    assert collect_pages(engine, make_settings(), now=NOW) == 2
    assert asked == [PAGE, PAGE, *(address(slug) for slug in SLUGS)]


def test_a_site_that_drops_www_does_not_bring_its_stories_back(engine):
    _add(engine)
    _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)
    with Session(engine) as session:  # the reader deleted one story
        gone = session.exec(select(Item).where(Item.external_id == key("new-one"))).one()
        session.add(Tombstone(source=gone.source, external_id=gone.external_id))
        session.delete(gone)
        session.commit()

    def moved(url: str) -> FetchOutcome:
        """The site now answers at its address without www, where its links are completed from."""
        return FetchOutcome(html=listing(*SLUGS), final_url="https://example.org/research", reason_code=None)

    heads = {url.replace("www.", ""): page for url, page in HEADS.items()}
    assert collect_pages(engine, make_settings(), fetch=moved, read_head=heads_of(heads), now=NOW) == 0
    assert [item.external_id for item in all_items(engine, ITEM_SOURCE)] == [key("new-two")]


def test_an_article_with_a_date_out_of_range_does_not_stop_the_source(engine):
    feed_id = _add(engine)
    _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)
    heads = {**HEADS, address("odd-date"): article("Odd date", "0001-01-01T00:00:00+01:00"),
             address("fine"): article("Fine", NOW.isoformat())}
    assert _collect(engine, {PAGE: listing("odd-date", "fine", *SLUGS)}, heads) == 2
    assert _feed(engine, feed_id).last_fetch_status == "ok"
    assert _collect(engine, {PAGE: listing("odd-date", "fine", *SLUGS)}, heads) == 0


def test_an_article_page_that_cannot_be_read_at_all_is_stored_with_the_link_text(engine):
    feed_id = _add(engine)
    _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)

    def read_head(url: str) -> str | None:
        if url == address("broken"):
            raise RuntimeError("the page broke the reader")
        return article("Fine", NOW.isoformat())

    new = collect_pages(engine, make_settings(), fetch=fetch_of({PAGE: listing("broken", "fine", *SLUGS)}),
                        read_head=read_head, now=NOW)
    assert new == 2
    stored = {item.external_id: item.title for item in all_items(engine, ITEM_SOURCE)}
    assert (stored[key("broken")], stored[key("fine")]) == ("Link to broken", "Fine")
    assert _feed(engine, feed_id).last_fetch_status == "ok"


def test_a_seen_list_written_with_whole_addresses_is_still_understood(engine):
    feed_id = _add(engine)
    with Session(engine) as session:
        save_state(session, feed_id, PageState(depth=1, seen=tuple(address(slug) for slug in SLUGS), first_done=True))
    assert _collect(engine, {PAGE: listing(*SLUGS)}, HEADS) == 0
    assert _state(engine, feed_id).seen == tuple(key(slug) for slug in SLUGS)


def test_a_source_removed_while_it_is_read_leaves_nothing_behind(engine):
    feed_id = _add(engine)

    def read_head(url: str) -> str | None:
        """Answer the header, and remove the source the way the reader would in the meantime."""
        with Session(engine) as session:
            row = session.get(Feed, feed_id)
            if row is not None:
                session.delete(row)
                session.commit()
                delete_state(session, feed_id)
        return HEADS[url]

    assert collect_pages(engine, make_settings(), fetch=fetch_of({PAGE: listing(*SLUGS)}),
                         read_head=read_head, now=NOW) == 0
    assert all_items(engine, ITEM_SOURCE) == []
    assert _state(engine, feed_id) is None


def test_the_seen_list_keeps_every_listed_address_when_its_history_is_long(engine, monkeypatch):
    monkeypatch.setattr("spyglass_service.radar.page_state.SEEN_LIMIT", 6)
    feed_id = _add(engine)
    _collect(engine, {PAGE: listing(*SLUGS)}, HEADS)
    older = tuple(f"old-{n}" for n in range(5))
    pages = {PAGE: listing(*older, *SLUGS)}
    assert _collect(engine, pages, {}) == 5
    # Only the four articles of the first listing are listed now; a new one arrives.
    assert _collect(engine, {PAGE: listing("latest", *SLUGS)}, {}) == 1
    seen = _state(engine, feed_id).seen
    assert len(seen) == 6
    assert {key("latest"), *(key(slug) for slug in SLUGS)} <= set(seen)
    assert _collect(engine, {PAGE: listing("latest", *SLUGS)}, {}) == 0
