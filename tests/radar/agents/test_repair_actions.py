"""The Following assistant's repair actions: test a source, try its fixes, and change its address.

Testing and trying fixes run directly; changing an address is always a proposal the reader
confirms, with an address the reader wrote or Spyglass returned, and no result carries a feed's
title or a site's name.
"""

import json

import pytest
from sqlmodel import Session

from spyglass_service import feed_discovery
from spyglass_service.feed_discovery import Candidate, DiscoverResult
from spyglass_service.feed_registry import NotAFeedError
from spyglass_service.models import Feed
from spyglass_service.radar import netguard
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.actions.registry import ActionContext, run_action
from spyglass_service.radar.agents.definitions import AGENTS
from spyglass_service.radar.agents.proposals import apply_proposal

from .conftest import calls, new_thread, proposal, run_turn

OLD = "https://journal.example/feed.xml"
NEW = "https://journal.example/rss/"
NAMES = ("Journal of Secrets", "Secret Title")


@pytest.fixture
def net(monkeypatch):
    """Feed reads without the network: every address reads as a feed titled with an outside name,
    except the old address, which is gone."""

    def read(url):
        if url == OLD:
            raise NotAFeedError(url, "unreachable", detail="HTTPStatusError: 404 Not Found")
        return url, {"title": "Secret Title", "items": 9, "newest": "2026-11-29T10:00:00+00:00"}

    monkeypatch.setattr(feed_actions, "_resolve_and_read", read)
    monkeypatch.setattr(netguard, "resolve", lambda host: ["93.184.216.34"])


def _source(db, url: str = OLD, **fields) -> int:
    """A failing feed whose name is outside text."""
    values = {"name": "Journal of Secrets", "kind": "rss", "added_via": "manual",
              "last_fetch_status": "error", "last_error": "HTTPStatusError: 404 Not Found", **fields}
    with Session(db) as session:
        feed = Feed(feed_url=url, **values)
        session.add(feed)
        session.commit()
        return feed.id


def _row(db, feed_id: int) -> Feed:
    """The stored row."""
    with Session(db) as session:
        return session.get(Feed, feed_id)


def _found(monkeypatch, address: str = NEW) -> None:
    """The feed finder finds the feed at `address`."""
    monkeypatch.setattr(feed_discovery, "discover", lambda url, depth, *, registry_urls: DiscoverResult(
        candidates=[Candidate(address, "Secret Title", "rss", False)]))


def _offered(events) -> dict | None:
    """The proposal of a stream, or None."""
    return next((e["proposal"] for e in events if e["type"] == "proposal"), None)


def _change_item(feed_id: int, address: str) -> dict:
    """A proposal item that changes a source's address."""
    return {"label": "x", "selected": True, "action": "sources_change_address",
            "args": {"id": feed_id, "address": address}}


def test_the_three_actions_belong_to_the_following_assistant() -> None:
    assert {"sources_test_source", "sources_try_fixes", "sources_change_address"} <= AGENTS["sources"].actions


def test_test_source_answers_fixed_words_only(db, settings, net) -> None:
    feed_id = _source(db, NEW, last_fetch_status=None, last_error=None)
    result = run_action(ActionContext(db, settings, None), "sources_test_source", {"id": feed_id}, actor="test")
    assert result.ok and result.result == {"id": feed_id, "works": True, "items": 9, "reason_code": None}


def test_try_fixes_offers_the_found_feed_address(db, settings, net, monkeypatch) -> None:
    feed_id = _source(db)
    _found(monkeypatch)
    result = run_action(ActionContext(db, settings, None), "sources_try_fixes", {"id": feed_id}, actor="test")
    assert result.ok and result.result == {
        "id": feed_id, "fixed": False, "tried": ["find_feed"], "reason_code": "not_found",
        "offer": {"kind": "address", "feed_url": NEW, "items": 9}}
    assert _row(db, feed_id).feed_url == OLD


def test_results_carry_no_outside_names(db, settings, net, monkeypatch) -> None:
    feed_id = _source(db)
    _found(monkeypatch)
    ctx = ActionContext(db, settings, None)
    answers = [run_action(ctx, "sources_test_source", {"id": feed_id}, actor="test"),
               run_action(ctx, "sources_try_fixes", {"id": feed_id}, actor="test"),
               run_action(ctx, "sources_change_address", {"id": feed_id, "address": NEW}, actor="test")]
    assert all(a.ok for a in answers)
    text = json.dumps([a.result for a in answers])
    assert not any(name in text for name in NAMES)
    assert answers[2].result == {"id": feed_id, "kind": "feed", "converted": False}


def test_duplicate_refusal_names_number_only(db, settings, net) -> None:
    feed_id = _source(db)
    other = _source(db, NEW, name="Volts")
    result = run_action(ActionContext(db, settings, None), "sources_change_address",
                        {"id": feed_id, "address": NEW}, actor="test")
    assert not result.ok and result.error == f"That address is already used by source {other}."
    assert "Volts" not in result.error


def test_change_address_proposal_needs_given_address(db, settings, net) -> None:
    feed_id = _source(db)
    tid = new_thread(db, settings, "sources")
    events, engine = run_turn(db, settings, tid, f"Source {feed_id} fails, please repair it.", [
        proposal([_change_item(feed_id, "https://elsewhere.example/feed.xml")]), "I could not offer that."])
    assert _offered(events) is None
    told = json.dumps(engine.calls[1]["messages"])
    assert "only an address the reader wrote or one Spyglass returned" in told  # dropped as not given
    assert _row(db, feed_id).feed_url == OLD


def test_an_address_the_reader_wrote_may_be_proposed(db, settings, net) -> None:
    feed_id = _source(db)
    tid = new_thread(db, settings, "sources")
    events, _engine = run_turn(db, settings, tid, f"Source {feed_id} moved to {NEW}", [
        proposal([_change_item(feed_id, NEW)])])
    offered = _offered(events)
    assert offered is not None
    label = offered["groups"][0]["items"][0]["label"]
    assert label.startswith("Change the address of the source") and "journal.example/rss" in label


def test_offered_address_may_be_proposed(db, settings, net, monkeypatch) -> None:
    feed_id = _source(db)
    _found(monkeypatch)
    tid = new_thread(db, settings, "sources")
    events, _engine = run_turn(db, settings, tid, f"Source {feed_id} fails, please repair it.", [
        calls(("sources_try_fixes", {"id": feed_id})), proposal([_change_item(feed_id, NEW)])])
    assert _offered(events) is not None


def test_apply_runs_change_address(db, settings, net) -> None:
    feed_id = _source(db)
    tid = new_thread(db, settings, "sources")
    events, _engine = run_turn(db, settings, tid, f"Source {feed_id} moved to {NEW}", [
        proposal([_change_item(feed_id, NEW)])])
    assert _row(db, feed_id).feed_url == OLD  # nothing changes before the reader confirms
    apply_proposal(db, settings, None, _offered(events)["id"], [0])
    assert _row(db, feed_id).feed_url == NEW


def test_change_address_is_never_a_direct_write(db, settings, net) -> None:
    feed_id = _source(db)
    tid = new_thread(db, settings, "sources")
    _events, engine = run_turn(db, settings, tid, f"Change the address of Journal of Secrets to {NEW}", [
        calls(("sources_change_address", {"id": feed_id, "address": NEW})), "Offered instead."])
    assert "offered as a proposal" in json.dumps(engine.calls[1]["messages"])
    assert _row(db, feed_id).feed_url == OLD


def test_a_built_in_change_chip_says_it_becomes_an_ordinary_source(db, settings, net) -> None:
    with Session(db) as session:
        papers = Feed(feed_url="spyglass-builtin:community_papers", name="Community papers (Hugging Face)",
                      kind="community_papers", added_via="manual")
        session.add(papers)
        session.commit()
        feed_id = papers.id
    tid = new_thread(db, settings, "sources")
    events, _engine = run_turn(db, settings, tid, f"Point community papers at {NEW}", [
        proposal([_change_item(feed_id, NEW)])])
    item = _offered(events)["groups"][0]["items"][0]
    assert "ordinary" in item["label"]
    assert "community votes stop" in item["detail"] and "added back from Add source" in item["detail"]


def test_the_page_text_gives_a_failing_source_its_fixed_reason(db, settings, net) -> None:
    from spyglass_service.radar.agents.prompt import overview_view

    feed_id = _source(db)
    result = run_action(ActionContext(db, settings, None), "sources_overview", {}, actor="test").result
    seen = next(s for s in overview_view(result)["sources"] if s["id"] == feed_id)
    assert seen["state"] == "failing" and seen["reason"] == "not_found"
    assert not any(name in json.dumps(seen) for name in NAMES)
