"""Test now reads every kind of source once through the guarded reader and stores nothing but the
outcome of the test on the source's own row."""

import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlmodel import Session, func, select

from spyglass_service.db import create_db_engine, init_db
from spyglass_service.feed_discovery import FetchOutcome
from spyglass_service.feed_registry import BUILTIN_READ_ADDRESS, NotAFeedError
from spyglass_service.models import Feed, Item, RunLog
from spyglass_service.radar import page_sources, source_test
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.following import source_view
from spyglass_service.radar.sources import hackernews, hf_papers

NOW = datetime(2026, 11, 30, 12, 0, 0)
PAPERS = json.dumps([
    {"paper": {"id": "2611.00001", "title": "One", "publishedAt": "2026-11-29T10:00:00.000Z"}},
    {"paper": {"id": "2611.00002", "title": "Two", "publishedAt": "2026-11-30T09:00:00.000Z"}},
]).encode()
LISTING = "".join(f'<a href="https://site.test/news/2026/story-{n}">Story number {n} here</a>' for n in range(8))


@pytest.fixture
def engine(tmp_path: Path):
    """A fresh database."""
    engine = create_db_engine(tmp_path / "t.db")
    init_db(engine)
    return engine


def _feed(engine, url: str = "https://journal.test/feed.xml", **fields) -> int:
    """Store a source created long before NOW and return its id."""
    values = {"name": "A Source", "kind": "rss", "added_via": "manual",
              "created_at": NOW - timedelta(days=90), "updated_at": NOW - timedelta(days=1), **fields}
    with Session(engine) as session:
        feed = Feed(feed_url=url, **values)
        session.add(feed)
        session.commit()
        return feed.id


def _papers_entry(engine, **fields) -> int:
    """The community papers entry."""
    return _feed(engine, "spyglass-builtin:community_papers", kind="community_papers",
                 name="Community papers (Hugging Face)", **fields)


def _test(engine, feed_id: int, **kwargs) -> source_test.SourceTestResult:
    """Run the test of one stored source and record its outcome at NOW."""
    with Session(engine) as session:
        feed = session.get(Feed, feed_id)
        result = source_test.test_source(session, feed, **kwargs)
        source_test.record_test(session, feed, result, NOW)
        return result


def test_builtin_test_reads_the_service(engine) -> None:
    feed_id = _papers_entry(engine)
    with Session(engine) as session:
        session.add(RunLog(source="radar:hf_papers", status="error", detail="ReadTimeout: slow",
                           started_at=NOW - timedelta(hours=2), finished_at=NOW - timedelta(hours=2)))
        session.commit()
        assert source_view(session, feed_id, now=NOW)["state"] == "failing"
    calls = []

    def fetch(url, params):
        """The service answering with two papers."""
        calls.append(url)
        return PAPERS

    result = _test(engine, feed_id, fetch=fetch)
    assert calls == [hf_papers.API_URL]
    assert (result.works, result.items, result.reason_code) == (True, 2, None)
    assert result.newest_at == datetime(2026, 11, 30, 9, 0, tzinfo=UTC)
    with Session(engine) as session:
        assert source_view(session, feed_id, now=NOW)["state"] == "working"


def test_hacker_news_test_runs_its_search_words(engine) -> None:
    feed_id = _feed(engine, "spyglass-builtin:hacker_news", kind="hacker_news", name="Hacker News",
                    search_text="medical imaging")
    seen = []

    def fetch(url, params):
        """The search service answering with one story per search."""
        seen.append(params.get("query"))
        return json.dumps({"hits": [{"objectID": str(len(seen)), "title": "A story", "points": 120,
                                     "created_at_i": int(time.time())}]}).encode()

    result = _test(engine, feed_id, fetch=fetch)
    assert seen == [None, "medical imaging"] and result.works and result.items == 2


def test_builtin_read_uses_the_given_timeout(engine, monkeypatch) -> None:
    feed_id = _papers_entry(engine)
    waits = []

    def get(url, params=None, *, timeout):
        """The guarded read, recording how long it may wait."""
        waits.append(timeout)
        return PAPERS

    monkeypatch.setattr(hf_papers, "http_get_bytes", get)
    _test(engine, feed_id, timeout=7.0)
    assert waits == [7.0]


def test_a_builtin_that_does_not_answer_fails_with_the_shared_reason(engine) -> None:
    feed_id = _papers_entry(engine)

    def fetch(url, params):
        """The service timing out."""
        import httpx
        raise httpx.ReadTimeout("The read operation timed out")

    result = _test(engine, feed_id, fetch=fetch)
    assert (result.works, result.reason_code) == (False, "no_answer")
    assert result.reason == "The service could not be read: the site did not answer."
    with Session(engine) as session:
        view = source_view(session, feed_id, now=NOW)
    assert view["state"] == "failing" and view["reason"] == "no_answer"
    assert view["state_detail"] == "The service could not be read: the site did not answer."


def test_failed_test_sets_failing_with_reason(engine) -> None:
    feed_id = _feed(engine, last_fetch_status="ok", last_fetch_at=NOW - timedelta(days=1))

    def read(url):
        """A read the site never answers."""
        raise NotAFeedError(url, "unreachable", detail="ConnectError: [Errno 11001] getaddrinfo failed")

    with patch.object(feed_actions, "_resolve_and_read", read):
        result = _test(engine, feed_id)
    assert (result.works, result.reason_code) == (False, "no_answer")
    with Session(engine) as session:
        view = source_view(session, feed_id, now=NOW)
        row = session.get(Feed, feed_id)
    assert view["state"] == "failing" and view["reason"] == "no_answer"
    assert view["state_detail"] == "The feed could not be read: the site did not answer."
    assert (row.last_test_status, row.last_test_reason, row.last_test_at) == ("error", "no_answer", NOW)
    assert row.last_fetch_status == "ok"  # a test writes only its own columns


def test_a_passing_feed_test_clears_a_stored_failure(engine) -> None:
    feed_id = _feed(engine, last_fetch_status="error", last_error="ReadTimeout: slow")
    with patch.object(feed_actions, "_resolve_and_read",
                      lambda url: (url, {"title": "Journal", "items": 4, "newest": "2026-11-29T10:00:00+00:00"})):
        result = _test(engine, feed_id)
    assert (result.works, result.items, result.feed_url, result.title, result.kind) == \
        (True, 4, "https://journal.test/feed.xml", "Journal", "rss")
    assert result.newest_at == datetime(2026, 11, 29, 10, 0, tzinfo=UTC)
    with Session(engine) as session:
        view = source_view(session, feed_id, now=NOW)
    assert view["state"] == "working" and view["reason"] is None


def test_a_collection_after_the_test_wins(engine) -> None:
    feed_id = _feed(engine, last_test_at=NOW - timedelta(hours=3), last_test_status="ok",
                    last_fetch_status="error", last_error="HTTP 404 Not Found", updated_at=NOW - timedelta(hours=1))
    with Session(engine) as session:
        view = source_view(session, feed_id, now=NOW)
    assert view["state"] == "failing" and view["reason"] == "not_found"


def test_an_area_change_after_a_passing_test_keeps_the_test_outcome(engine) -> None:
    feed_id = _feed(engine, last_fetch_status="error", last_error="ReadTimeout: slow")
    with Session(engine) as session:
        session.add(RunLog(source="rss", status="ok", started_at=NOW - timedelta(hours=2),
                           finished_at=NOW - timedelta(hours=2)))
        session.commit()
    with patch.object(feed_actions, "_resolve_and_read", lambda url: (url, {"title": "J", "items": 1, "newest": None})):
        _test(engine, feed_id)
    with Session(engine) as session:
        feed = session.get(Feed, feed_id)
        feed.source_kind, feed.updated_at = "research", NOW + timedelta(minutes=5)  # what an edit of the row writes
        session.add(feed)
        session.commit()
        assert source_view(session, feed_id, now=NOW)["state"] == "working"


def test_a_feed_collection_after_the_test_is_dated_by_its_run(engine) -> None:
    feed_id = _feed(engine, last_test_at=NOW - timedelta(hours=3), last_test_status="ok",
                    last_fetch_status="error", last_error="HTTP 404 Not Found", updated_at=NOW - timedelta(days=2))
    with Session(engine) as session:
        session.add(RunLog(source="rss", status="ok", started_at=NOW - timedelta(hours=1),
                           finished_at=NOW - timedelta(hours=1)))
        session.commit()
        assert source_view(session, feed_id, now=NOW)["state"] == "failing"


def test_a_feed_read_that_runs_out_of_time_did_not_answer(engine) -> None:
    feed_id = _feed(engine)

    def slow(url):
        """A read slower than the limit."""
        time.sleep(0.5)
        return url, {"title": "Late", "items": 1, "newest": None}

    with patch.object(feed_actions, "_resolve_and_read", slow):
        result = _test(engine, feed_id, timeout=0.05)
    assert (result.works, result.reason_code) == (False, "no_answer")


def test_a_page_source_is_checked_and_its_failure_mapped(engine, monkeypatch) -> None:
    feed_id = _feed(engine, "https://site.test/news/", kind="page")
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=None, final_url=None, reason_code="blocked"))
    result = _test(engine, feed_id)
    assert (result.works, result.reason_code, result.kind) == (False, "refused", "page")
    assert result.reason == "The page could not be read: the site refused access."


def test_a_working_page_source_counts_its_links(engine, monkeypatch) -> None:
    feed_id = _feed(engine, "https://site.test/news/", kind="page")
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=LISTING, final_url=url, reason_code=None))
    result = _test(engine, feed_id)
    assert result.works and result.items == 8 and result.kind == "page"


def test_test_stores_no_items_and_no_runlog(engine) -> None:
    feed_id = _papers_entry(engine)
    _test(engine, feed_id, fetch=lambda url, params: PAPERS)
    with Session(engine) as session:
        assert session.exec(select(func.count(Item.id))).one() == 0
        assert session.exec(select(func.count(RunLog.id))).one() == 0


def test_switched_off_source_stays_off(engine) -> None:
    feed_id = _papers_entry(engine, enabled=False)
    _test(engine, feed_id, fetch=lambda url, params: PAPERS)
    with Session(engine) as session:
        view = source_view(session, feed_id, now=NOW)
        assert session.get(Feed, feed_id).enabled is False
    assert view["state"] == "off" and view["enabled"] is False


def test_last_good_at_is_newest_success(engine) -> None:
    feed_id = _papers_entry(engine)
    with Session(engine) as session:
        session.add(RunLog(source="radar:hf_papers", status="ok", detail="3 new",
                           started_at=NOW - timedelta(hours=5), finished_at=NOW - timedelta(hours=5)))
        session.add(RunLog(source="radar:hf_papers", status="error", detail="ReadTimeout: slow",
                           started_at=NOW - timedelta(hours=1), finished_at=NOW - timedelta(hours=1)))
        session.commit()
        assert source_view(session, feed_id, now=NOW)["last_good_at"] == \
            (NOW - timedelta(hours=5)).replace(tzinfo=UTC).isoformat()
    _test(engine, feed_id, fetch=lambda url, params: PAPERS)
    with Session(engine) as session:
        assert source_view(session, feed_id, now=NOW)["last_good_at"] == NOW.replace(tzinfo=UTC).isoformat()


def test_a_feed_last_good_at_is_its_last_successful_collection(engine) -> None:
    feed_id = _feed(engine, last_fetch_status="error", last_error="ReadTimeout",
                    last_fetch_at=NOW - timedelta(days=7))
    with Session(engine) as session:
        assert source_view(session, feed_id, now=NOW)["last_good_at"] == \
            (NOW - timedelta(days=7)).replace(tzinfo=UTC).isoformat()


def test_builtin_address_is_the_real_address(engine) -> None:
    papers = _papers_entry(engine)
    hn = _feed(engine, "spyglass-builtin:hacker_news", kind="hacker_news", name="Hacker News",
               search_text="imaging")
    with Session(engine) as session:
        views = [source_view(session, papers, now=NOW), source_view(session, hn, now=NOW)]
    assert [v["address"] for v in views] == [hf_papers.API_URL, hackernews.API_URL]
    assert [v["search_words"] for v in views] == [None, "imaging"]
    assert "spyglass-builtin:" not in json.dumps(views)


def test_the_read_addresses_are_the_readers_own() -> None:
    assert BUILTIN_READ_ADDRESS == {"hacker_news": hackernews.API_URL, "community_papers": hf_papers.API_URL}


def test_an_unstored_private_address_is_refused_without_a_read() -> None:
    calls = []
    with patch.object(feed_actions, "_resolve_and_read", lambda url: calls.append(url)):
        result = source_test.test_address("http://127.0.0.1:9999/feed.xml", expect="feed")
    assert result.works is False and result.reason_code == "other" and calls == []


def test_an_unstored_page_reads_as_a_page(monkeypatch) -> None:
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=LISTING, final_url=url, reason_code=None))
    result = source_test.test_address("https://site.test/news/", expect="page")
    assert (result.works, result.kind, result.items, result.feed_url) == (True, "page", 8, "https://site.test/news/")


def test_any_tries_a_page_when_the_address_is_not_a_feed(monkeypatch) -> None:
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=LISTING, final_url=url, reason_code=None))

    def not_a_feed(url):
        """A page that is not a feed."""
        raise NotAFeedError(url, "not_a_feed")

    with patch.object(feed_actions, "_resolve_and_read", not_a_feed):
        result = source_test.test_address("https://site.test/news/", expect="any")
    assert result.works and result.kind == "page"


def _dead_names(monkeypatch, dead: str) -> None:
    """Every name resolves to a public address except `dead`, whose lookup fails."""
    from spyglass_service.radar import netguard

    def resolve(host):
        if host == dead:
            raise OSError("getaddrinfo failed")
        return ["93.184.216.34"]

    monkeypatch.setattr(netguard, "resolve", resolve)


def test_an_unresolvable_host_did_not_answer(monkeypatch) -> None:
    from spyglass_service.radar import netguard

    _dead_names(monkeypatch, "dead.example")
    with patch.object(feed_actions, "_resolve_and_read", lambda url: pytest.fail("read an unresolvable host")):
        result = source_test.test_address("https://dead.example/feed.xml", expect="feed")
    assert (result.works, result.reason_code, result.reason) == (False, "no_answer", netguard.UNREACHABLE)
    assert "private" not in result.reason


def test_a_slow_page_source_test_stops_at_its_limit(engine, monkeypatch) -> None:
    feed_id = _feed(engine, "https://site.test/news/", kind="page")

    def slow(url):
        """A page that drips its answer slower than the limit."""
        time.sleep(0.6)
        return FetchOutcome(html=LISTING, final_url=url, reason_code=None)

    monkeypatch.setattr(page_sources, "default_fetch", slow)
    started = time.monotonic()
    result = _test(engine, feed_id, timeout=0.05)
    assert (result.works, result.reason_code) == (False, "no_answer")
    assert time.monotonic() - started < 0.5
