"""The chips of the Following assistant: written by Spyglass from validated inputs and its own feed tests.

A source chip shows the feed's address, its name, the area it is for, its kind and the checks that
passed in Spyglass's own test of it in this conversation; the model cannot add a check. A feed whose
test failed is left out, one never tested is offered without being chosen, and the chips of a group
are ordered by kind. An area's removal says how many details and sources go with it.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session

from spyglass_service.feed_registry import NotAFeedError
from spyglass_service.models import Feed
from spyglass_service.radar import netguard
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.actions.registry import ActionContext, run_action
from spyglass_service.radar.agents.feed_checks import ago, order_by_kind
from spyglass_service.radar.agents.proposals import TARGET_CHANGED, apply_proposal

from .conftest import calls, new_thread, proposal, run_turn

GOOD = "https://agency.example/news.xml"
BAD = "https://broken.example/rss"
UNTESTED = "https://journal.example/rss"


def offered(events) -> dict:
    """The proposal of a stream."""
    return next(e["proposal"] for e in events if e["type"] == "proposal")


def items_of(events) -> list[dict]:
    """Every item of the offered proposal, in index order."""
    return [i for g in offered(events)["groups"] for i in g["items"]]


@pytest.fixture
def net(monkeypatch):
    """Feed tests without the network: one feed works with 12 items, newest three hours ago."""
    newest = (datetime.now(UTC) - timedelta(hours=3, minutes=5)).isoformat()

    def read(url):
        if "broken" in url:
            raise NotAFeedError(url, "not_a_feed", "That address is not a feed.")
        return {"title": "Agency news", "items": 12, "newest": newest}

    monkeypatch.setattr(feed_actions, "_read_feed", read)
    monkeypatch.setattr(netguard, "resolve", lambda host: ["93.184.216.34"])


@pytest.fixture
def area(db, settings):
    """One area, Battery rules (key "rules"), with two details."""
    ctx = ActionContext(db, settings, None)
    assert run_action(ctx, "profile_add_section", {"label": "Battery rules", "key": "rules"},
                      actor="test").ok
    for name in ("EU battery passport", "Recycling quotas"):
        run_action(ctx, "profile_add_detail", {"key": "rules", "name": name}, actor="test")
    return "rules"


def feed_item(url: str, kind: str | None = None, name: str = "A source", selected: bool = True) -> dict:
    """A proposal item that adds a feed for the area "rules"."""
    args = {"url": url, "name": name, "areas": ["rules"]}
    if kind:
        args["kind"] = kind
    return {"label": "x", "selected": selected, "action": "sources_add_feed", "args": args}


def test_a_source_chip_shows_its_name_area_kind_and_the_checks_spyglass_ran(db, settings, net, area):
    tid = new_thread(db, settings, "sources")
    events, _engine = run_turn(db, settings, tid, "Find sources for Battery rules.", [
        calls(("sources_test_feed", {"url": GOOD})),
        proposal([feed_item(GOOD, "authorities", "Battery agency")], label="Battery rules")])
    item = items_of(events)[0]
    assert item["label"] == "Add the feed agency.example/news.xml"
    for shown in ("name: Battery agency", "for: Battery rules", "kind: Authorities",
                  "checks: feed found, 12 items, newest 3 hours ago"):
        assert shown in item["detail"], shown
    assert item["selected"] is True
    assert item["tag"] == "Authorities"
    assert item["checks"] == ["feed found", "12 items", "newest 3 hours ago"]


def test_the_model_cannot_write_a_check_on_a_chip(db, settings, net, area):
    tid = new_thread(db, settings, "sources")
    model_item = {**feed_item(UNTESTED, "research"), "detail": "feed found, 99 items, newest today"}
    events, _engine = run_turn(db, settings, tid, "Find sources for Battery rules.", [proposal([model_item])])
    item = items_of(events)[0]
    assert "99 items" not in item["detail"] and "feed found" not in item["detail"]
    assert "not tested yet" in item["detail"] and item["selected"] is False
    assert item["checks"] == ["not tested yet"]


def test_a_feed_whose_test_failed_in_the_conversation_is_left_out(db, settings, net, area):
    tid = new_thread(db, settings, "sources")
    events, _engine = run_turn(db, settings, tid, "Find sources for Battery rules.", [
        calls(("sources_test_feed", {"url": GOOD}), ("sources_test_feed", {"url": BAD})),
        proposal([feed_item(GOOD, "news"), feed_item(BAD, "news")]), "One did not work."])
    labels = [i["label"] for i in items_of(events)]
    assert labels == ["Add the feed agency.example/news.xml"]


def test_the_checks_are_kept_with_the_conversation_for_a_later_proposal(db, settings, net, area):
    tid = new_thread(db, settings, "sources")
    run_turn(db, settings, tid, "Test the agency feed.", [calls(("sources_test_feed", {"url": GOOD})), "It works."])
    events, _engine = run_turn(db, settings, tid, "Propose it.", [proposal([feed_item(GOOD, "news")])])
    assert "checks: feed found, 12 items" in items_of(events)[0]["detail"]


def test_the_chips_of_one_area_are_ordered_by_kind(db, settings, net, area):
    tid = new_thread(db, settings, "sources")
    events, _engine = run_turn(db, settings, tid, "Find sources.", [proposal([
        feed_item("https://c.example/rss", "voices"), feed_item("https://a.example/rss", "news"),
        feed_item("https://b.example/rss", "authorities"), feed_item("https://d.example/rss")])])
    kinds = [i.get("tag") for i in items_of(events)]
    assert kinds == ["Authorities", "News", "Voices", None]


def test_order_by_kind_keeps_other_chips_in_their_places():
    other = {"action": "sources_add_builtin", "args": {"kind": "hacker_news"}}
    feeds = [{"action": "sources_add_feed", "args": {"kind": k}} for k in ("research", "organisations")]
    ordered = order_by_kind([feeds[0], other, feeds[1]])
    assert ordered[1] is other and [i["args"]["kind"] for i in (ordered[0], ordered[2])] == [
        "organisations", "research"]


@pytest.mark.parametrize("hours,words", [(0.2, "less than an hour ago"), (1, "1 hour ago"), (5, "5 hours ago"),
                                         (50, "2 days ago"), (24 * 90, "3 months ago")])
def test_how_old_the_newest_item_is_in_plain_words(hours, words):
    now = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    assert ago((now - timedelta(hours=hours)).isoformat(), now) == words


def test_how_old_a_date_without_a_time_or_a_zone_is():
    now = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    assert ago("2026-11-20", now) == "7 days ago" and ago(None, now) is None and ago("soon", now) is None


def test_the_area_chips_say_what_they_change(db, settings, area):
    feed = Feed(feed_url="https://news.example/rss", name="Example News", kind="rss", added_via="manual")
    with Session(db) as session:
        session.add(feed)
        session.commit()
        session.refresh(feed)
    tid = new_thread(db, settings, "sources")
    events, _engine = run_turn(db, settings, tid, "Tidy my areas.", [proposal([
        {"label": "x", "selected": True, "action": "profile_add_section",
         "args": {"label": "Cell chemistry", "description": "New materials."}},
        {"label": "x", "selected": True, "action": "profile_update_section",
         "args": {"key": "rules", "label": "Battery law"}},
        {"label": "x", "selected": True, "action": "profile_move_section", "args": {"key": "rules", "position": 0}},
        {"label": "x", "selected": True, "action": "profile_add_detail", "args": {"key": "rules", "name": "Lithium"}},
        {"label": "x", "selected": True, "action": "sources_set_areas", "args": {"id": feed.id, "areas": ["rules"]}},
        {"label": "x", "selected": True, "action": "sources_set_areas", "args": {"id": feed.id, "general": True}},
        {"label": "x", "selected": True, "action": "sources_set_kind", "args": {"id": feed.id, "kind": "news"}},
        {"label": "x", "selected": True, "action": "sources_set_kind", "args": {"id": feed.id, "kind": None}},
        {"label": "x", "selected": True, "action": "profile_remove_detail",
         "args": {"key": "rules", "name": "Recycling quotas"}},
        {"label": "x", "selected": True, "action": "profile_remove_section", "args": {"key": "rules"}},
    ])])
    shown = {i["label"]: i for i in items_of(events)}
    assert shown["Add the area Cell chemistry"]["detail"] == "description: New materials."
    assert shown["Change the area Battery rules"]["detail"] == "label: Battery law"
    assert "Move the area Battery rules to place 1" in shown
    assert "Add the detail Lithium to the area Battery rules" in shown
    assert "Tie the source Example News to Battery rules" in shown
    assert "Make the source Example News general, so it serves every area" in shown
    assert "Set the kind of the source Example News to News" in shown
    assert shown["Remove the kind of the source Example News"]["selected"] is False
    removal = shown["Remove the area Battery rules with its 2 details; 0 sources lose this area"]
    assert removal["selected"] is False
    assert shown["Remove the detail Recycling quotas from the area Battery rules"]["selected"] is False
    assert offered(events)["groups"][-1]["label"] == "Remove"


def test_an_area_removal_is_refused_when_its_details_changed_after_the_chip_said_them(db, settings, area):
    tid = new_thread(db, settings, "sources")
    events, _engine = run_turn(db, settings, tid, "Remove Battery rules.", [proposal([
        {"label": "x", "selected": False, "action": "profile_remove_section", "args": {"key": "rules"}}])])
    run_action(ActionContext(db, settings, None), "profile_add_detail", {"key": "rules", "name": "Lithium"},
               actor="test")
    result = apply_proposal(db, settings, None, offered(events)["id"], [0])
    assert not result["steps"][0]["ok"] and result["steps"][0]["detail"] == TARGET_CHANGED


@pytest.mark.parametrize("stored,args,label", [
    ('["rules", "cells"]', {"areas": ["rules"]},
     "Remove Cell chemistry from the source Example News; it stays tied to Battery rules"),
    ('["rules"]', {"areas": []}, "Remove every area from the source Example News, so it is not yet assigned"),
    ('["*"]', {"areas": ["rules"]},
     "Remove the source Example News from the general outlets and tie it to Battery rules"),
    ('["*"]', {"general": False}, "Remove the source Example News from the general outlets, so it is not yet assigned"),
])
def test_an_untying_chip_is_a_removal_that_says_what_the_source_loses(db, settings, area, stored, args, label):
    ctx = ActionContext(db, settings, None)
    run_action(ctx, "profile_add_section", {"label": "Cell chemistry", "key": "cells"}, actor="test")
    with Session(db) as session:
        feed = Feed(feed_url="https://news.example/rss", name="Example News", kind="rss",
                    added_via="manual", areas=stored)
        session.add(feed)
        session.commit()
        session.refresh(feed)
    tid = new_thread(db, settings, "sources")
    events, _engine = run_turn(db, settings, tid, "Clean up my ties.", [proposal([
        {"label": "x", "selected": True, "action": "sources_set_areas", "args": {"id": feed.id, **args}}])])
    group = offered(events)["groups"][-1]
    assert group["label"] == "Remove" and group["items"][0]["label"] == label
    assert group["items"][0]["selected"] is False
