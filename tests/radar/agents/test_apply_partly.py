"""A press that writes part of a proposal and leaves it open.

Some values of the reader's own can only be refused while they are written: an address that turns
out not to be a feed, a line that is already listed, a time that does not exist. The items that
could be written are written and remembered, the proposal stays open, and a later press runs only
what is still to do. The closing press stores the proposal with everything that was written.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlmodel import Session, select

from spyglass_service.feed_registry import NotAFeedError
from spyglass_service.models import Feed
from spyglass_service.radar import netguard
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.actions.registry import ActionContext, run_action
from spyglass_service.radar.agents import prompt
from spyglass_service.radar.agents.conversations import thread_view
from spyglass_service.radar.agents.proposals import apply_proposal, proposal_view
from spyglass_service.radar.models import AgentProposal

from .conftest import calls
from .test_edits import item, offer, profile_of

GOOD = "https://agency.example/news.xml"
NO_FEED = "https://not-a-feed.example/page"
OWN = "https://reader-choice.example/feed"


@pytest.fixture
def net(monkeypatch):
    """Feed reads without the network: every address is a feed with 12 items, except NO_FEED."""
    newest = (datetime.now(UTC) - timedelta(hours=3, minutes=5)).isoformat()

    def probe(url: str) -> tuple[str, str, str]:
        if url == NO_FEED:
            raise NotAFeedError(url, "not_a_feed", "That address is not a feed.")
        return url, "A feed", "rss"

    monkeypatch.setattr(feed_actions, "_read_feed",
                        lambda url: {"title": "A feed", "items": 12, "newest": newest})
    monkeypatch.setattr(feed_actions, "_probe", probe)
    monkeypatch.setattr(netguard, "resolve", lambda host: ["93.184.216.34"])


@pytest.fixture
def area(db, settings) -> str:
    """One area, Battery rules (key "rules")."""
    ctx = ActionContext(db, settings, None)
    assert run_action(ctx, "profile_add_section", {"label": "Battery rules", "key": "rules"},
                      actor="test").ok
    return "rules"


def stored(db, proposal_id: int) -> AgentProposal:
    """The stored row of a proposal."""
    with Session(db) as session:
        return session.get(AgentProposal, proposal_id)


def feeds(db) -> list[str]:
    """The addresses of the followed feeds, in the order they were added."""
    with Session(db) as session:
        return [feed.feed_url for feed in session.exec(select(Feed).order_by(Feed.id))]


def sources(db, settings) -> dict:
    """A proposal of one tested source for the area Battery rules."""
    return offer(db, settings, [("Battery rules", [item(
        "sources_add_feed", {"url": GOOD, "name": "Battery agency", "areas": ["rules"]})])],
        agent="sources", before=[calls(("sources_test_feed", {"url": GOOD}))])


def test_an_own_address_that_is_no_feed_leaves_the_proposal_open(db, settings, net, area):
    shown = sources(db, settings)
    first = apply_proposal(db, settings, None, shown["id"], [0],
                           added=[{"group": 0, "values": {"url": NO_FEED}}])
    # The offered source is written; the reader's own address is not, and the proposal is not used up.
    assert first["applied"] is False and [s["ok"] for s in first["steps"]] == [True, False]
    assert first["done"] == [0] and first["added_done"] == []
    assert feeds(db) == [GOOD] and stored(db, shown["id"]).applied is False
    second = apply_proposal(db, settings, None, shown["id"], [0],
                            added=[{"group": 0, "values": {"url": OWN}}])
    # The corrected address is added, and the source that was written already is not run again.
    assert second["applied"] is True and [s["ok"] for s in second["steps"]] == [True, True]
    assert feeds(db) == [GOOD, OWN]
    closed = proposal_view(stored(db, shown["id"]))
    assert closed["applied"] is True and len(closed["applied_steps"]) == 2
    assert [entry["selected"] for entry in closed["groups"][0]["items"]] == [True, True]
    assert all("done" not in entry for entry in closed["groups"][0]["items"])


def test_a_line_that_is_already_listed_leaves_the_proposal_open(db, settings):
    ctx = ActionContext(db, settings, None)
    assert run_action(ctx, "profile_add_avoid", {"text": "Stock tips"}, actor="test").ok
    shown = offer(db, settings, [("Leave out", [item("profile_add_avoid", {"text": "Celebrity news"})])])
    first = apply_proposal(db, settings, None, shown["id"], [0],
                           added=[{"group": 0, "values": {"text": "Stock tips"}},
                                  {"group": 0, "values": {"text": "Horoscopes"}}])
    assert first["applied"] is False and first["done"] == [0]
    # The rows that were written are named by their place among the rows that were sent.
    assert first["added_done"] == [1]
    assert profile_of(db)["avoid"] == ["Stock tips", "Celebrity news", "Horoscopes"]
    second = apply_proposal(db, settings, None, shown["id"], [0],
                            added=[{"group": 0, "values": {"text": "Sports results"}}])
    assert second["applied"] is True and all(s["ok"] for s in second["steps"])
    assert len(second["steps"]) == 3
    assert profile_of(db)["avoid"] == ["Stock tips", "Celebrity news", "Horoscopes", "Sports results"]
    closed = proposal_view(stored(db, shown["id"]))
    assert len(closed["groups"][0]["items"]) == 3 and len(closed["applied_steps"]) == 3


def test_a_changed_setting_that_is_refused_while_written_can_be_corrected(db, settings):
    shown = offer(db, settings, [("Brief", [item(
        "settings_set", {"group": "brief", "values": {"radar_brief_time": "06:30"}})])], agent="settings")
    first = apply_proposal(db, settings, None, shown["id"], [0], edits={0: {"value": "25:99"}})
    assert first["applied"] is False and first["steps"][0]["ok"] is False and first["done"] == []
    assert stored(db, shown["id"]).applied is False
    second = apply_proposal(db, settings, None, shown["id"], [0], edits={0: {"value": "06:45"}})
    assert second["applied"] is True and second["steps"][0]["ok"] is True


def test_what_was_written_is_shown_as_done_and_is_never_run_or_changed_again(db, settings):
    ctx = ActionContext(db, settings, None)
    assert run_action(ctx, "profile_add_avoid", {"text": "Stock tips"}, actor="test").ok
    shown = offer(db, settings, [
        ("About you", [item("profile_set_statement", {"statement": "I build batteries."})]),
        ("Leave out", [item("profile_add_avoid", {"text": "Celebrity news"})])])
    apply_proposal(db, settings, None, shown["id"], [0, 1], edits={0: {"statement": "I design cells."}},
                   added=[{"group": 1, "values": {"text": "Stock tips"}}])
    open_view = proposal_view(stored(db, shown["id"]))
    flat = [entry for group in open_view["groups"] for entry in group["items"]]
    assert open_view["applied"] is False and [entry.get("done") for entry in flat] == [True, True]
    assert flat[0]["fields"][0]["value"] == "I design cells."
    # A later press cannot change what is done, and pressing with nothing more closes the proposal.
    closing = apply_proposal(db, settings, None, shown["id"], [0], edits={0: {"statement": "Something else."}})
    assert closing["applied"] is True and [s["ok"] for s in closing["steps"]] == [True, True]
    assert profile_of(db)["statement"] == "I design cells."
    assert profile_of(db)["avoid"] == ["Stock tips", "Celebrity news"]
    again = apply_proposal(db, settings, None, shown["id"], [0, 1])
    assert again == {"applied": True, "steps": closing["steps"], "message": closing["message"]}


def test_a_value_the_assistant_offered_that_fails_still_closes_the_proposal(db, settings):
    ctx = ActionContext(db, settings, None)
    assert run_action(ctx, "profile_add_avoid", {"text": "Celebrity news"}, actor="test").ok
    shown = offer(db, settings, [("Leave out", [
        item("profile_add_avoid", {"text": "Celebrity news"}), item("profile_add_avoid", {"text": "Horoscopes"})])])
    result = apply_proposal(db, settings, None, shown["id"], [0, 1])
    # Nothing here is the reader's own value, so there is nothing for the reader to correct.
    assert result["applied"] is True and [s["ok"] for s in result["steps"]] == [False, True]


def test_the_model_is_told_which_items_of_an_open_proposal_are_written(db, settings, net, area):
    shown = sources(db, settings)
    apply_proposal(db, settings, None, shown["id"], [0], added=[{"group": 0, "values": {"url": NO_FEED}}])
    row = stored(db, shown["id"])
    told = prompt._proposal_line(SimpleNamespace(proposal=row))
    assert "sources_add_feed" in told and ": applied" in told and ": offered" not in told
    assert thread_view(db, row.thread_id)["messages"][-1]["proposal"]["applied"] is False
