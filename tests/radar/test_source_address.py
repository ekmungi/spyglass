"""Every source's address can be edited: the new address is read through the guarded reader first,
and only an address that reads as the same type of source is saved, with its stories moved."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from spyglass_service.app import create_app
from spyglass_service.collectors.base import CollectedItem
from spyglass_service.collectors.rss import RssCollector
from spyglass_service.config import Settings
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.feed_discovery import FetchOutcome
from spyglass_service.feed_registry import NotAFeedError
from spyglass_service.models import Feed, Item
from spyglass_service.radar import page_sources
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.following import source_view
from spyglass_service.radar.page_state import PageState, load_state, save_state
from spyglass_service.radar.source_address import AddressRefused, change_address, follow_as_page
from spyglass_service.radar.sources.legacy import RecentRssCollector

OLD = "https://journal.test/feed.xml"
NEW = "https://journal.test/rss/"


def _listing(prefix: str, count: int = 6) -> str:
    """A listing page with `count` article links under `prefix`."""
    return "".join(f'<a href="{prefix}/story-{n}">A readable story title {n}</a>' for n in range(count))


@pytest.fixture
def engine(tmp_path: Path):
    """A fresh database."""
    engine = create_db_engine(tmp_path / "t.db")
    init_db(engine)
    return engine


def _feed(engine, url: str = OLD, **fields) -> int:
    """Store a source and return its id."""
    values = {"name": "Journal", "kind": "rss", "added_via": "manual", "areas": '["health"]',
              "source_kind": "research", "name_overridden": True, **fields}
    with Session(engine) as session:
        feed = Feed(feed_url=url, **values)
        session.add(feed)
        session.commit()
        return feed.id


def _items(engine, feed_url: str, count: int, source: str = "rss") -> None:
    """Store stories collected from `feed_url`."""
    with Session(engine) as session:
        for n in range(count):
            session.add(Item(source=source, external_id=f"{feed_url}-{n}", title=f"Story {n}",
                             url=f"https://journal.test/{n}", feed_url=feed_url))
        session.commit()


def _reads_as_feed(url):
    """Every address reads as a feed and resolves to itself."""
    return url, {"title": "Journal", "items": 7, "newest": "2026-11-29T10:00:00+00:00"}


def _change(engine, feed_id: int, address: str, tmp_path: Path) -> Feed:
    """Change a source's address with the reader's list in `tmp_path`."""
    with Session(engine) as session:
        return change_address(session, feed_id, address, reader_path=tmp_path / "reader.db")


def _row(engine, feed_id: int) -> Feed:
    """The stored row."""
    with Session(engine) as session:
        return session.get(Feed, feed_id)


def test_feed_to_working_feed_keeps_ties_and_count(engine, tmp_path) -> None:
    feed_id = _feed(engine, last_fetch_status="error", last_error="HTTP 404 Not Found")
    _items(engine, OLD, 3)
    with patch.object(feed_actions, "_resolve_and_read", _reads_as_feed):
        _change(engine, feed_id, NEW, tmp_path)
    row = _row(engine, feed_id)
    assert (row.feed_url, row.name, row.areas, row.source_kind, row.enabled) == \
        (NEW, "Journal", '["health"]', "research", True)
    assert row.last_test_status == "ok"
    with Session(engine) as session:
        assert {i.feed_url for i in session.exec(select(Item)).all()} == {NEW}
        view = source_view(session, feed_id)
    assert view["stories_30d"] == 3 and view["state"] == "working" and view["address"] == NEW


def test_failed_read_saves_nothing(engine, tmp_path) -> None:
    feed_id = _feed(engine)
    _items(engine, OLD, 2)

    def read(url):
        """The new address does not answer."""
        raise NotAFeedError(url, "unreachable", detail="ConnectError: getaddrinfo failed")

    with patch.object(feed_actions, "_resolve_and_read", read), pytest.raises(AddressRefused) as refused:
        _change(engine, feed_id, NEW, tmp_path)
    assert refused.value.code == "not_read" and "did not answer" in str(refused.value)
    assert _row(engine, feed_id).feed_url == OLD
    with Session(engine) as session:
        assert {i.feed_url for i in session.exec(select(Item)).all()} == {OLD}


def test_feed_to_page_is_refused(engine, tmp_path, monkeypatch) -> None:
    feed_id = _feed(engine)
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=_listing("https://journal.test/news"), final_url=url,
                                                 reason_code=None))

    def not_a_feed(url):
        """A web page, not a feed."""
        raise NotAFeedError(url, "not_a_feed")

    with patch.object(feed_actions, "_resolve_and_read", not_a_feed), pytest.raises(AddressRefused) as refused:
        _change(engine, feed_id, "https://journal.test/news/", tmp_path)
    assert refused.value.code == "type_change"
    assert _row(engine, feed_id).feed_url == OLD


def test_page_address_change_relearns_pattern(engine, tmp_path, monkeypatch) -> None:
    feed_id = _feed(engine, "https://site.test/news/", kind="page")
    _items(engine, "https://site.test/news/", 2, source="page")
    with Session(engine) as session:
        save_state(session, feed_id, PageState(depth=1, seen=("site.test/news/a",), first_done=True))
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=_listing("https://site.test/articles/2026/11"), final_url=url,
                                                 reason_code=None))
    _change(engine, feed_id, "https://site.test/articles/", tmp_path)
    row = _row(engine, feed_id)
    assert (row.feed_url, row.kind) == ("https://site.test/articles/", "page")
    with Session(engine) as session:
        state = load_state(session, feed_id)
        assert {i.feed_url for i in session.exec(select(Item)).all()} == {"https://site.test/articles/"}
    assert state.depth == 3 and state.seen == ("site.test/news/a",) and state.first_done is True


@pytest.mark.parametrize("typed", ["https://other.test/feed/", "  http://other.test/feed ", "http://www.other.test/feed"])
def test_duplicate_by_resolved_address(engine, tmp_path, typed) -> None:
    feed_id = _feed(engine)
    other = _feed(engine, "https://other.test/feed", name="Volts")
    with patch.object(feed_actions, "_resolve_and_read", lambda url: pytest.fail("read a duplicate")), \
            pytest.raises(AddressRefused) as refused:
        _change(engine, feed_id, typed, tmp_path)
    assert (refused.value.code, refused.value.other_id) == ("duplicate", other)
    assert str(refused.value) == "That address is already followed as Volts."
    assert _row(engine, feed_id).feed_url == OLD


def test_an_address_that_resolves_to_a_followed_feed_is_a_duplicate(engine, tmp_path) -> None:
    feed_id = _feed(engine)
    other = _feed(engine, "https://www.youtube.com/feeds/videos.xml?channel_id=UC1", name="A channel")
    with patch.object(feed_actions, "_resolve_and_read",
                      lambda url: ("https://www.youtube.com/feeds/videos.xml?channel_id=UC1", {"title": "C", "items": 1,
                                                                                                "newest": None})), \
            pytest.raises(AddressRefused) as refused:
        _change(engine, feed_id, "https://www.youtube.com/@achannel", tmp_path)
    assert (refused.value.code, refused.value.other_id) == ("duplicate", other)


def test_the_same_address_is_unchanged(engine, tmp_path) -> None:
    feed_id = _feed(engine)
    with pytest.raises(AddressRefused) as refused:
        _change(engine, feed_id, "  https://journal.test/feed.xml ", tmp_path)
    assert refused.value.code == "unchanged"


def test_a_move_from_http_to_https_of_its_own_address_is_saved(engine, tmp_path) -> None:
    feed_id = _feed(engine, "http://journal.test/feed.xml")
    with patch.object(feed_actions, "_resolve_and_read", _reads_as_feed):
        _change(engine, feed_id, "https://www.journal.test/feed.xml", tmp_path)
    assert _row(engine, feed_id).feed_url == "https://www.journal.test/feed.xml"


def test_an_unresolvable_new_address_is_not_called_private(engine, tmp_path, monkeypatch) -> None:
    from spyglass_service.radar import netguard

    def resolve(host):
        if host == "dead.example":
            raise OSError("getaddrinfo failed")
        return ["93.184.216.34"]

    monkeypatch.setattr(netguard, "resolve", resolve)
    feed_id = _feed(engine)
    with pytest.raises(AddressRefused) as refused:
        _change(engine, feed_id, "https://dead.example/feed.xml", tmp_path)
    assert refused.value.code == "not_read" and "private" not in str(refused.value)
    assert _row(engine, feed_id).feed_url == OLD


@pytest.mark.parametrize("address", ["http://192.168.1.1/feed", "http://localhost/", "file:///C:/Windows/win.ini"])
def test_private_address_refused(engine, tmp_path, address) -> None:
    feed_id = _feed(engine)
    with patch.object(feed_actions, "_resolve_and_read", lambda url: pytest.fail("read a private address")), \
            pytest.raises(AddressRefused) as refused:
        _change(engine, feed_id, address, tmp_path)
    assert refused.value.code == "not_allowed" and str(refused.value).endswith(".")
    assert _row(engine, feed_id).feed_url == OLD


def test_old_address_stories_do_not_return(engine, tmp_path, monkeypatch) -> None:
    from reader import make_reader

    feed_id = _feed(engine)
    with make_reader(str(tmp_path / "reader.db")) as reader:
        reader.add_feed(OLD)
    with patch.object(feed_actions, "_resolve_and_read", _reads_as_feed):
        _change(engine, feed_id, NEW, tmp_path)
    with make_reader(str(tmp_path / "reader.db")) as reader:
        assert [f.url for f in reader.get_feeds()] == [NEW]
    # An entry the reader still holds under the old address is not stored again as new.
    old_entry = CollectedItem(source="rss", external_id="e1", title="Old", url="https://journal.test/e1", feed_url=OLD)
    new_entry = CollectedItem(source="rss", external_id="e2", title="New", url="https://journal.test/e2", feed_url=NEW)
    monkeypatch.setattr(RssCollector, "collect", lambda self: [old_entry, new_entry])
    with Session(engine) as session:
        enabled = {f.feed_url for f in session.exec(select(Feed)).all() if f.enabled}
    kept = RecentRssCollector(RssCollector([], tmp_path / "reader.db"), enabled, 21).collect()
    assert [i.external_id for i in kept] == ["e2"]


def test_follow_as_page_copies_ties_and_switches_feed_off(engine, monkeypatch) -> None:
    feed_id = _feed(engine, "https://site.test/feed.xml", last_fetch_status="error", last_error="ParserError: xml")
    _items(engine, "https://site.test/feed.xml", 2)
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=_listing("https://site.test/news"), final_url=url,
                                                 reason_code=None))
    with Session(engine) as session:
        page = follow_as_page(session, feed_id, "https://site.test/news/")
        page_id = page.id
    new, old = _row(engine, page_id), _row(engine, feed_id)
    assert (new.feed_url, new.kind, new.name, new.areas, new.source_kind, new.enabled) == \
        ("https://site.test/news/", "page", "Journal", '["health"]', "research", True)
    assert old.enabled is False and old.feed_url == "https://site.test/feed.xml"
    with Session(engine) as session:
        assert load_state(session, page_id).depth == 1
        assert len(session.exec(select(Item)).all()) == 2  # the feed's stories stay


def test_follow_as_page_at_a_slash_variant_moves_the_stories_to_the_page_address(engine, tmp_path, monkeypatch) -> None:
    feed_id = _feed(engine, "https://site.test/news")
    _items(engine, "https://site.test/news", 2)
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=_listing("https://site.test/news"), final_url=url,
                                                 reason_code=None))
    with Session(engine) as session:
        page = follow_as_page(session, feed_id, "https://site.test/news/", reader_path=tmp_path / "reader.db")
        assert page.id == feed_id
    with Session(engine) as session:
        assert len(session.exec(select(Feed)).all()) == 1
        assert {i.feed_url for i in session.exec(select(Item)).all()} == {"https://site.test/news/"}
    assert _row(engine, feed_id).feed_url == "https://site.test/news/"


def test_follow_as_page_at_the_feed_own_address_converts_the_row(engine, tmp_path, monkeypatch) -> None:
    from reader import make_reader

    feed_id = _feed(engine, "https://site.test/news/", last_fetch_status="error", last_error="ParserError: xml")
    _items(engine, "https://site.test/news/", 3)
    with make_reader(str(tmp_path / "reader.db")) as reader:
        reader.add_feed("https://site.test/news/")
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=_listing("https://site.test/news"), final_url=url,
                                                 reason_code=None))
    with Session(engine) as session:
        page = follow_as_page(session, feed_id, "https://site.test/news/", reader_path=tmp_path / "reader.db")
    row = _row(engine, feed_id)
    assert page.id == feed_id
    assert (row.kind, row.feed_url, row.name, row.areas, row.source_kind, row.enabled) == \
        ("page", "https://site.test/news/", "Journal", '["health"]', "research", True)
    with Session(engine) as session:
        assert len(session.exec(select(Feed)).all()) == 1
        assert load_state(session, feed_id).depth == 1
        view = source_view(session, feed_id)
    assert view["stories_30d"] == 3 and view["state"] == "working" and view["page"] is True
    with make_reader(str(tmp_path / "reader.db")) as reader:
        assert list(reader.get_feeds()) == []  # the feed reader no longer reads it as a feed


@pytest.fixture
def client(tmp_path: Path):
    """The app on a temporary data folder with the scheduler off."""
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    with TestClient(create_app(settings, skip_startup_embed=True)) as test_client:
        yield test_client


BASE = "/api/radar/following/sources"


def test_the_address_route_answers_the_changed_source(client) -> None:
    feed_id = _feed(client.app.state.engine)
    with patch.object(feed_actions, "_resolve_and_read", _reads_as_feed):
        body = client.put(f"{BASE}/{feed_id}/address", json={"address": NEW}).json()
    assert body["id"] == feed_id and body["address"] == NEW and body["state"] == "working"


def test_the_address_route_refuses_with_a_sentence(client) -> None:
    feed_id = _feed(client.app.state.engine)
    _feed(client.app.state.engine, NEW, name="Volts")
    response = client.put(f"{BASE}/{feed_id}/address", json={"address": NEW})
    assert response.status_code == 422 and response.json()["detail"] == "That address is already followed as Volts."
    assert client.put(f"{BASE}/999/address", json={"address": NEW}).status_code == 404


def test_the_follow_as_page_route_answers_both_rows(client, monkeypatch) -> None:
    feed_id = _feed(client.app.state.engine, "https://site.test/feed.xml")
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=_listing("https://site.test/news"), final_url=url,
                                                 reason_code=None))
    body = client.post(f"{BASE}/{feed_id}/follow-as-page", json={"address": "https://site.test/news/"}).json()
    assert body["source"]["page"] is True and body["old"]["id"] == feed_id and body["old"]["enabled"] is False


def test_search_words_keep_builtin(client) -> None:
    engine = client.app.state.engine
    hn = _feed(engine, "spyglass-builtin:hacker_news", kind="hacker_news", name="Hacker News", areas=None)
    other = _feed(engine)
    body = client.patch(f"{BASE}/{hn}", json={"search_words": "  medical imaging "}).json()
    assert body["builtin"] == "hacker_news" and body["search_words"] == "medical imaging"
    assert _row(engine, hn).search_text == "medical imaging" and _row(engine, hn).kind == "hacker_news"
    refused = client.patch(f"{BASE}/{other}", json={"search_words": "x"})
    assert refused.status_code == 422 and refused.json()["detail"] == "Only Hacker News has search words."


def test_last_test_time_is_recent_after_a_save(engine, tmp_path) -> None:
    feed_id = _feed(engine)
    with patch.object(feed_actions, "_resolve_and_read", _reads_as_feed):
        _change(engine, feed_id, NEW, tmp_path)
    tested = _row(engine, feed_id).last_test_at
    assert abs(tested.replace(tzinfo=UTC) - datetime.now(UTC)) < timedelta(minutes=1)
