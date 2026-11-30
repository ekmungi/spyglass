"""The feed actions: find, test and add a feed, switch it, rename it and remove it."""

import time

import pytest
from sqlmodel import Session, select

from spyglass_service import feed_registry
from spyglass_service.feed_discovery import Candidate, DiscoverResult
from spyglass_service.feed_registry import NotAFeedError
from spyglass_service.models import Card, Feed, Item
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.models import ActionLog

from .conftest import run

SITE = "https://news.example.org/"
FEED = "https://news.example.org/feed.xml"


def _feeds(ctx) -> list[Feed]:
    """Every stored feed."""
    with Session(ctx.engine) as session:
        return list(session.exec(select(Feed)).all())


@pytest.fixture
def valid_feed(monkeypatch):
    """Make every address validate as a working feed called "Example News"."""
    monkeypatch.setattr(feed_registry, "_validate_feed", lambda url, path: ("Example News", "rss"))


def test_finding_the_feed_of_a_page_lists_its_candidates(source_ctx, monkeypatch) -> None:
    seen = {}

    def fake(url, deep, registry_urls):
        seen.update(url=url, deep=deep, known=registry_urls)
        return DiscoverResult(candidates=[Candidate(FEED, "Example News", "rss", False)])

    monkeypatch.setattr(feed_actions, "_discover", fake)
    result = run(source_ctx, "sources_find_feed", url=SITE)
    assert result.ok
    assert result.result["candidates"] == [
        {"feed_url": FEED, "name": "Example News", "kind": "rss", "already_subscribed": False}]
    assert seen["url"] == SITE and seen["deep"] is False


def test_a_page_that_blocks_automated_visits_gives_a_reason_and_a_known_address_still_adds(
        source_ctx, monkeypatch, valid_feed) -> None:
    blocked = DiscoverResult(reason="This site blocked automated access.", reason_code="blocked")
    monkeypatch.setattr(feed_actions, "_discover", lambda url, deep, known: blocked)
    found = run(source_ctx, "sources_find_feed", url=SITE)
    assert found.ok and found.result["candidates"] == [] and found.result["reason_code"] == "blocked"
    added = run(source_ctx, "sources_add_feed", url=FEED)
    assert added.ok and added.result["added"] is True
    assert [f.feed_url for f in _feeds(source_ctx)] == [FEED]


def test_finding_a_feed_on_a_private_address_is_refused_without_a_request(source_ctx, monkeypatch) -> None:
    monkeypatch.setattr(feed_actions, "_discover", lambda *a: pytest.fail("no request may be made"))
    result = run(source_ctx, "sources_find_feed", url="http://127.0.0.1:8080/")
    assert result.ok and result.result["candidates"] == []
    assert "private network" in result.result["reason"]


def test_a_search_that_takes_too_long_gives_a_plain_reason(source_ctx, monkeypatch) -> None:
    monkeypatch.setattr(feed_actions, "FIND_LIMIT", 0.2)
    monkeypatch.setattr(feed_actions, "_discover", lambda *a: time.sleep(1.5))
    started = time.monotonic()
    result = run(source_ctx, "sources_find_feed", url=SITE)
    assert time.monotonic() - started < 1.0
    assert result.ok and result.result["reason_code"] == "timeout"


def test_testing_a_real_feed_reports_title_item_count_and_newest_date(source_ctx, fixtures_web_url) -> None:
    result = run(source_ctx, "sources_test_feed", url=f"{fixtures_web_url}/sample_feed.xml")
    assert result.ok
    got = result.result
    assert set(got) == {"works", "feed_url", "title", "items", "newest", "reason"}
    assert got["feed_url"] == f"{fixtures_web_url}/sample_feed.xml"
    assert got["works"] is True and got["title"] and got["items"] == 2 and got["reason"] is None
    assert got["newest"].startswith("2026-06-10")


def test_testing_an_address_that_is_not_a_feed_says_why(source_ctx, fixtures_web_url) -> None:
    result = run(source_ctx, "sources_test_feed", url=f"{fixtures_web_url}/not_a_feed.txt")
    assert result.ok
    assert result.result["works"] is False and result.result["items"] == 0
    assert result.result["title"] is None and result.result["newest"] is None
    assert result.result["reason"]


def test_testing_a_local_file_or_private_address_is_refused(source_ctx) -> None:
    for url in ("file:///C:/secret.xml", "C:\\secret.xml", "http://192.168.1.5/feed.xml"):
        result = run(source_ctx, "sources_test_feed", url=url)
        assert result.ok and result.result["works"] is False and result.result["reason"], url


def test_testing_an_address_that_times_out_fails_within_the_limit(source_ctx, monkeypatch) -> None:
    monkeypatch.setattr(feed_actions, "FEED_LIMIT", 0.2)
    monkeypatch.setattr(feed_actions, "_read_feed", lambda url: time.sleep(1.5))
    started = time.monotonic()
    result = run(source_ctx, "sources_test_feed", url=FEED)
    assert time.monotonic() - started < 1.0
    assert result.result["works"] is False and "in time" in result.result["reason"]


def test_adding_a_feed_stores_it_with_the_title_or_the_given_name(source_ctx, valid_feed) -> None:
    result = run(source_ctx, "sources_add_feed", url=FEED)
    assert result.ok
    assert result.result["label"] == "Added the feed" and result.result["detail"] == "Example News"
    named = run(source_ctx, "sources_add_feed", url="https://other.example.org/rss", name="My name")
    assert named.result["detail"] == "My name"
    assert sorted(f.name for f in _feeds(source_ctx)) == ["Example News", "My name"]


def test_adding_the_same_feed_twice_keeps_one(source_ctx, valid_feed) -> None:
    first = run(source_ctx, "sources_add_feed", url=FEED)
    second = run(source_ctx, "sources_add_feed", url=FEED, name="Another name")
    assert first.ok and second.ok and second.result["added"] is False
    assert second.result["id"] == first.result["id"]
    feeds = _feeds(source_ctx)
    assert len(feeds) == 1 and feeds[0].name == "Example News"


@pytest.mark.parametrize("kind,reason", [
    ("not_a_feed", "That address is not a feed."),
    ("unreachable", "The site could not be reached."),
    ("unreachable", "The site redirected in a loop."),
])
def test_an_address_that_is_not_a_working_feed_fails_plainly_and_adds_nothing(
        source_ctx, monkeypatch, kind, reason) -> None:
    def refuse(url, path):
        raise NotAFeedError(url, kind, reason)

    monkeypatch.setattr(feed_registry, "_validate_feed", refuse)
    result = run(source_ctx, "sources_add_feed", url=FEED)
    assert not result.ok and result.error == reason
    assert _feeds(source_ctx) == []


def test_an_address_that_never_answers_fails_within_the_limit_and_adds_nothing(source_ctx, monkeypatch) -> None:
    monkeypatch.setattr(feed_actions, "FEED_LIMIT", 0.2)
    monkeypatch.setattr(feed_registry, "_validate_feed", lambda url, path: time.sleep(1.0) or ("Late", "rss"))
    started = time.monotonic()
    result = run(source_ctx, "sources_add_feed", url=FEED)
    assert time.monotonic() - started < 0.9
    assert not result.ok and "in time" in result.error
    time.sleep(1.2)  # the abandoned check ends; it has nothing to write
    assert _feeds(source_ctx) == []


def test_adding_a_local_file_or_a_private_address_is_refused(source_ctx, valid_feed) -> None:
    for url in ("file:///C:/feed.xml", "http://10.0.0.8/feed.xml"):
        assert not run(source_ctx, "sources_add_feed", url=url).ok, url
    assert _feeds(source_ctx) == []


def test_a_feed_can_be_switched_off_and_on_and_renamed(source_ctx, valid_feed) -> None:
    feed_id = run(source_ctx, "sources_add_feed", url=FEED).result["id"]
    off = run(source_ctx, "sources_set_feed_enabled", id=feed_id, enabled=False)
    assert off.ok and off.result["enabled"] is False and off.result["label"] == "Turned the feed off"
    on = run(source_ctx, "sources_set_feed_enabled", id=feed_id, enabled=True)
    assert on.result["enabled"] is True and on.result["label"] == "Turned the feed on"
    renamed = run(source_ctx, "sources_rename_feed", id=feed_id, name="Daily reading")
    assert renamed.ok and renamed.result["detail"] == "Daily reading"
    assert _feeds(source_ctx)[0].name == "Daily reading"


def test_a_feed_that_does_not_exist_is_refused_with_a_sentence(source_ctx) -> None:
    for action, args in (("sources_set_feed_enabled", {"enabled": True}), ("sources_rename_feed", {"name": "x"}),
                         ("sources_remove_feed", {})):
        result = run(source_ctx, action, id=99, **args)
        assert not result.ok and result.error == "There is no feed with that number."


def test_removing_a_feed_removes_its_items_and_cards(source_ctx) -> None:
    with Session(source_ctx.engine) as session:
        feed = Feed(feed_url=FEED, name="Example News", kind="rss", added_via="manual")
        item = Item(source="rss", external_id="1", title="T", url="https://news.example.org/1", feed_url=FEED)
        session.add(feed)
        session.add(item)
        session.commit()
        session.add(Card(item_id=item.id, summary="s"))
        session.commit()
        feed_id = feed.id
    result = run(source_ctx, "sources_remove_feed", id=feed_id)
    assert result.ok and result.result["cards_removed"] == 1 and result.result["detail"] == "Example News"
    with Session(source_ctx.engine) as session:
        assert session.exec(select(Feed)).all() == []
        assert session.exec(select(Card)).all() == []
        assert session.exec(select(Item)).all() == []


def test_each_write_is_recorded_and_a_read_is_not(source_ctx, valid_feed, monkeypatch) -> None:
    monkeypatch.setattr(feed_actions, "_discover", lambda *a: DiscoverResult(reason="none", reason_code="no_feeds"))
    run(source_ctx, "sources_find_feed", url=SITE)
    run(source_ctx, "sources_add_feed", url=FEED)
    with Session(source_ctx.engine) as session:
        assert [r.action for r in session.exec(select(ActionLog)).all()] == ["sources_add_feed"]


def test_the_real_check_of_a_feed_reads_a_local_fixture(fixtures_web_url) -> None:
    got = feed_actions._read_feed(f"{fixtures_web_url}/sample_feed.xml")
    assert got["items"] == 2 and got["title"]


GUARD_BREAKERS = ["http://a..b/", "http://" + "a" * 70 + ".example.org/", "http://[::1/"]
GENERIC = "That did not work, and nothing was changed."


@pytest.mark.parametrize("url", GUARD_BREAKERS)
def test_an_address_that_breaks_the_guard_gives_each_action_its_own_plain_failure(source_ctx, url) -> None:
    tested = run(source_ctx, "sources_test_feed", url=url)
    assert tested.ok and set(tested.result) == {"works", "title", "items", "newest", "reason", "reason_code"}
    assert tested.result["works"] is False and tested.result["reason"]
    found = run(source_ctx, "sources_find_feed", url=url)
    assert found.ok and found.result["candidates"] == [] and found.result["reason"]
    added = run(source_ctx, "sources_add_feed", url=url)
    assert not added.ok and added.error and added.error != GENERIC
    assert _feeds(source_ctx) == []


def test_adding_a_feed_fetches_once_and_builds_the_row_from_that_check(source_ctx, monkeypatch) -> None:
    """The first, time-limited check is the only fetch: a second one that stalls cannot hold the turn."""
    calls = []

    def once_then_stall(url, path):
        calls.append(url)
        if len(calls) > 1:
            time.sleep(3.0)
        return "Example News", "rss"

    monkeypatch.setattr(feed_registry, "_validate_feed", once_then_stall)
    started = time.monotonic()
    result = run(source_ctx, "sources_add_feed", url=FEED, name="Mine")
    assert time.monotonic() - started < 1.5 and result.ok and len(calls) == 1
    feed = _feeds(source_ctx)[0]
    assert (feed.feed_url, feed.name, feed.kind, feed.enabled, feed.name_overridden, feed.added_via) == (
        FEED, "Mine", "rss", True, True, "manual")
    plain = run(source_ctx, "sources_add_feed", url="https://other.example.org/rss")
    assert plain.ok and [f.name_overridden for f in _feeds(source_ctx) if f.name == "Example News"] == [False]
