"""Try fixes: a fixed ladder of fixes chosen by the plain reason of a failure, under one time limit,
with nothing saved until the reader presses a button."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.feed_discovery import Candidate, DiscoverResult
from spyglass_service.models import Feed
from spyglass_service.radar import source_fixes, source_test
from spyglass_service.radar.page_links import PageOffer
from spyglass_service.radar.source_test import SourceTestResult

NOW = datetime(2026, 11, 30, 12, 0, 0)


class FakeClock:
    """A clock that only moves when a wait or a read moves it."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _ok(address: str = "https://journal.test/feed.xml", items: int = 5, kind: str = "rss") -> SourceTestResult:
    """A read that works."""
    return SourceTestResult(works=True, items=items, newest_at=datetime(2026, 11, 29, tzinfo=UTC), reason_code=None,
                            reason=None, feed_url=address, title="Journal", kind=kind)


def _fail(code: str, reason: str = "It failed.") -> SourceTestResult:
    """A read that does not work."""
    return SourceTestResult(works=False, items=0, newest_at=None, reason_code=code, reason=reason,
                            feed_url=None, title=None, kind=None)


@pytest.fixture
def engine(tmp_path: Path):
    """A fresh database."""
    engine = create_db_engine(tmp_path / "t.db")
    init_db(engine)
    return engine


def _feed(engine, url: str = "https://journal.test/feed.xml", **fields) -> int:
    """Store a failing feed and return its id."""
    values = {"name": "Journal", "kind": "rss", "added_via": "manual", "last_fetch_status": "error",
              "last_error": "ReadTimeout: timed out", "created_at": NOW - timedelta(days=90),
              "updated_at": NOW - timedelta(hours=1), **fields}
    with Session(engine) as session:
        feed = Feed(feed_url=url, **values)
        session.add(feed)
        session.commit()
        return feed.id


def _fix(engine, feed_id: int, clock: FakeClock | None = None, discover=None, **kwargs) -> source_fixes.FixResult:
    """Run the fixes of one source with a fake clock."""
    clock = clock or FakeClock()
    with Session(engine) as session:
        feed = session.get(Feed, feed_id)
        return source_fixes.try_fixes(session, feed, clock=clock, sleep=clock.sleep,
                                      discover=discover or _no_discover, **kwargs)


def _no_discover(url, depth, *, registry_urls):
    """A feed finder that must not be called."""
    raise AssertionError("the feed finder was called")


def _row(engine, feed_id: int) -> Feed:
    """The stored row."""
    with Session(engine) as session:
        return session.get(Feed, feed_id)


def test_timeout_then_retry_works(engine, monkeypatch) -> None:
    feed_id = _feed(engine)
    waits = []

    def read(session, feed, *, timeout, fetch=None):
        """The site answers on the longer wait."""
        waits.append(timeout)
        return _ok()

    monkeypatch.setattr(source_test, "test_source", read)
    result = _fix(engine, feed_id)
    assert result.fixed is True and result.tried == ("retry",) and result.offer is None
    assert waits == [source_fixes.FIRST_WAIT]
    row = _row(engine, feed_id)
    assert row.last_test_status == "ok" and row.feed_url == "https://journal.test/feed.xml"


def test_a_second_read_after_a_pause_can_work(engine, monkeypatch) -> None:
    feed_id = _feed(engine, last_error="HTTPStatusError: 503 Service Unavailable")
    answers = iter([_fail("site_error"), _ok()])
    clock = FakeClock()

    def read(session, feed, *, timeout, fetch=None):
        """The site fails once, then answers."""
        clock.now += 1
        return next(answers)

    monkeypatch.setattr(source_test, "test_source", read)
    result = _fix(engine, feed_id, clock=clock)
    assert result.fixed is True and result.tried == ("retry", "retry_again")


def test_slow_site_ends_inside_limit(engine, monkeypatch) -> None:
    feed_id = _feed(engine)
    clock = FakeClock()
    waits = []

    def read(session, feed, *, timeout, fetch=None):
        """A site so slow that every read waits its full time."""
        waits.append(timeout)
        clock.now += timeout
        return _fail("no_answer")

    monkeypatch.setattr(source_test, "test_source", read)
    result = _fix(engine, feed_id, clock=clock)
    assert result.fixed is False and result.tried == ("retry", "retry_again")
    assert clock.now <= source_fixes.FIX_LIMIT
    assert waits == [35.0, 22.0]
    assert "none of it worked" in result.message


def test_the_second_read_is_skipped_when_little_time_remains(engine, monkeypatch) -> None:
    feed_id = _feed(engine)
    clock = FakeClock()

    def read(session, feed, *, timeout, fetch=None):
        """A slow failing read."""
        clock.now += timeout
        return _fail("no_answer")

    monkeypatch.setattr(source_test, "test_source", read)
    result = _fix(engine, feed_id, clock=clock, limit=45.0)
    assert result.tried == ("retry",) and clock.now <= 45.0


def test_not_found_offers_found_feed_and_changes_nothing(engine, monkeypatch) -> None:
    feed_id = _feed(engine, last_error="HTTPStatusError: 404 Not Found")
    asked = []

    def discover(url, depth, *, registry_urls):
        """The site's feed, found at a new address."""
        asked.append(url)
        return DiscoverResult(candidates=[Candidate("https://journal.test/rss/", "Journal", "rss", False)])

    monkeypatch.setattr(source_test, "test_address", lambda address, *, expect, timeout: _ok(address, items=9))
    result = _fix(engine, feed_id, discover=discover)
    assert asked == ["https://journal.test/"]
    assert result.fixed is False and result.tried == ("find_feed",)
    assert result.offer == source_fixes.FixOffer(kind="address", address="https://journal.test/rss/", items=9,
                                                 newest_at=datetime(2026, 11, 29, tzinfo=UTC))
    row = _row(engine, feed_id)
    assert row.feed_url == "https://journal.test/feed.xml" and row.last_test_status is None


def test_not_a_feed_without_feed_offers_page_source(engine, monkeypatch) -> None:
    feed_id = _feed(engine, "https://site.test/news/feed", last_error="ParserError: not a feed")
    offer = PageOffer(address="https://site.test/news/", depth=1, count=12, titles=("One",))

    def discover(url, depth, *, registry_urls):
        """No feed, but a page that lists articles."""
        return DiscoverResult(candidates=[], reason="No feed", reason_code="no_feeds", page=offer)

    result = _fix(engine, feed_id, discover=discover)
    assert result.tried == ("find_feed", "page_offer")
    assert result.offer == source_fixes.FixOffer(kind="page_source", address="https://site.test/news/", items=12,
                                                 newest_at=None)
    assert _row(engine, feed_id).kind == "rss"


def test_a_page_at_the_feed_own_address_is_offered_in_place(engine) -> None:
    feed_id = _feed(engine, "https://site.test/news/", last_error="ParserError: not a feed")
    offer = PageOffer(address="https://site.test/news/", depth=1, count=12, titles=("One",))

    def discover(url, depth, *, registry_urls):
        """No feed; the page is the feed's own address."""
        return DiscoverResult(candidates=[], reason="No feed", reason_code="no_feeds", page=offer)

    result = _fix(engine, feed_id, discover=discover)
    assert result.tried == ("find_feed", "page_offer")
    assert result.offer == source_fixes.FixOffer(kind="page_source", address="https://site.test/news/", items=12,
                                                 newest_at=None, in_place=True)
    assert "this row" in result.message
    assert _row(engine, feed_id).kind == "rss"  # nothing changes before the press


def test_refused_looks_for_another_feed_of_the_site(engine, monkeypatch) -> None:
    feed_id = _feed(engine, "https://journal.test/blocked.xml", last_error="HTTP 403 Forbidden")

    def discover(url, depth, *, registry_urls):
        """The site's feeds, the refused one among them."""
        return DiscoverResult(candidates=[Candidate("https://journal.test/blocked.xml", "Old", "rss", True),
                                          Candidate("https://journal.test/atom.xml", "Atom", "rss", False)])

    monkeypatch.setattr(source_test, "test_address", lambda address, *, expect, timeout: _ok(address))
    result = _fix(engine, feed_id, discover=discover)
    assert result.offer is not None and result.offer.address == "https://journal.test/atom.xml"


def test_certificate_tries_nothing(engine, monkeypatch) -> None:
    feed_id = _feed(engine, last_error="SSLError: certificate verify failed")
    monkeypatch.setattr(source_test, "test_source", lambda *a, **k: pytest.fail("read"))
    result = _fix(engine, feed_id)
    assert result.tried == () and result.offer is None and result.reason_code == "certificate"
    assert "never skips" in result.message


def test_builtin_only_retries(engine, monkeypatch) -> None:
    feed_id = _feed(engine, "spyglass-builtin:community_papers", kind="community_papers",
                    name="Community papers", last_error="HTTP 404 Not Found")
    monkeypatch.setattr(source_test, "test_source", lambda *a, **k: pytest.fail("read"))
    result = _fix(engine, feed_id)  # the feed finder raises if called
    assert result.tried == () and result.fixed is False


def test_builtin_retry_works(engine, monkeypatch) -> None:
    feed_id = _feed(engine, "spyglass-builtin:community_papers", kind="community_papers",
                    name="Community papers", last_error="ReadTimeout: slow")
    monkeypatch.setattr(source_test, "test_source", lambda session, feed, *, timeout, fetch=None: _ok(kind=feed.kind))
    result = _fix(engine, feed_id)
    assert result.fixed is True and result.tried == ("retry",)


def test_already_followed_candidates_are_not_offered(engine, monkeypatch) -> None:
    feed_id = _feed(engine, last_error="HTTPStatusError: 404 Not Found")
    _feed(engine, "https://journal.test/other.xml", name="Other", last_fetch_status="ok", last_error=None)

    def discover(url, depth, *, registry_urls):
        """Only feeds that are already followed, one spelled differently."""
        return DiscoverResult(candidates=[Candidate("http://www.journal.test/other.xml/", "Other", "rss", False),
                                          Candidate("https://journal.test/feed.xml", "Journal", "rss", True)])

    monkeypatch.setattr(source_test, "test_address", lambda *a, **k: pytest.fail("tested an already followed feed"))
    result = _fix(engine, feed_id, discover=discover)
    assert result.offer is None and result.tried == ("find_feed",)


def test_a_source_that_is_not_failing_has_nothing_to_fix(engine) -> None:
    feed_id = _feed(engine, last_fetch_status="ok", last_error=None)
    result = _fix(engine, feed_id)
    assert result.tried == () and result.fixed is False and result.reason_code is None


def test_a_switched_off_source_stays_off_after_a_working_retry(engine, monkeypatch) -> None:
    feed_id = _feed(engine, enabled=False)
    monkeypatch.setattr(source_test, "test_source", lambda session, feed, *, timeout, fetch=None: _ok())
    assert _fix(engine, feed_id).fixed is True
    assert _row(engine, feed_id).enabled is False


def test_the_fixes_address_answers_the_result_and_the_row(tmp_path: Path, monkeypatch) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    monkeypatch.setattr(source_test, "test_source", lambda session, feed, *, timeout, fetch=None: _ok())
    with TestClient(create_app(settings, skip_startup_embed=True)) as client:
        feed_id = _feed(client.app.state.engine)
        body = client.post(f"/api/radar/following/sources/{feed_id}/fixes").json()
        missing = client.post("/api/radar/following/sources/999/fixes")
    assert body["fixed"] is True and body["tried"] == ["retry"] and body["offer"] is None
    assert body["source"]["state"] == "working" and body["message"]
    assert missing.status_code == 404


def test_a_page_at_a_slash_variant_of_the_feed_address_is_offered_in_place(engine) -> None:
    feed_id = _feed(engine, "https://site.test/news", last_error="ParserError: not a feed")
    offer = PageOffer(address="https://site.test/news/", depth=1, count=12, titles=("One",))

    def discover(url, depth, *, registry_urls):
        """No feed; the page is the feed's own address with a closing slash."""
        return DiscoverResult(candidates=[], reason="No feed", reason_code="no_feeds", page=offer)

    result = _fix(engine, feed_id, discover=discover)
    assert result.offer is not None and result.offer.in_place is True


def test_the_https_spelling_of_a_moved_feed_may_be_offered(engine, monkeypatch) -> None:
    feed_id = _feed(engine, "http://journal.test/feed.xml", last_error="HTTPStatusError: 404 Not Found")

    def discover(url, depth, *, registry_urls):
        """The same feed, now served over https."""
        return DiscoverResult(candidates=[Candidate("https://journal.test/feed.xml", "Journal", "rss", False)])

    monkeypatch.setattr(source_test, "test_address", lambda address, *, expect, timeout: _ok(address))
    result = _fix(engine, feed_id, discover=discover)
    assert result.offer is not None and result.offer.address == "https://journal.test/feed.xml"
