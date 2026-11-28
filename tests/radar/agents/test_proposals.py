"""Proposals: checked on arrival, stored with their calls, shown as labels, applied exactly once."""

import logging
import threading
import time

import pytest
from sqlmodel import Session

from spyglass_service.radar.actions import profile_actions
from spyglass_service.radar.agents.conversations import thread_view
from spyglass_service.radar.agents.definitions import AGENTS
from spyglass_service.radar.agents.proposals import (
    NOTHING_SELECTED,
    ProposalChoiceError,
    ProposalNotFound,
    apply_proposal,
    check_proposal,
)
from spyglass_service.radar.agents.protocol import parse_reply
from spyglass_service.radar.models import AgentProposal, dumps, loads
from spyglass_service.radar.profile import get_profile

from .conftest import new_thread, proposal, run_turn, write_log


def avoid_item(name: str, selected: bool = True) -> dict:
    """A proposal item that adds a line to leave out (a write of the Profile page)."""
    return {"label": name, "selected": selected, "action": "profile_add_avoid",
            "args": {"text": name}}


def offer(db, settings, items: list[dict], agent: str = "profile") -> dict:
    """Run a turn whose answer is a proposal of `items`; return the proposal as streamed."""
    tid = new_thread(db, settings, agent)
    events, _engine = run_turn(db, settings, tid, "Suggest something.",
                               [proposal(items), "Some were left out."])
    return next(e["proposal"] for e in events if e["type"] == "proposal")


def avoid_lines(db) -> list[str]:
    """The profile's lines to leave out, in order."""
    with Session(db) as session:
        return list((get_profile(session) or {}).get("avoid") or [])


def test_a_proposal_is_stored_with_its_items_and_shown_without_calls(db, settings):
    tid = new_thread(db, settings)
    two = {"proposal": {"intro": "Choose.", "button": "Put this in my profile", "groups": [
        {"label": "Topics", "items": [avoid_item("Robotics"), avoid_item("Imaging", False)]},
        {"label": "Leave out", "items": [{"label": "Celebrity news", "selected": True,
                                          "action": "profile_add_avoid",
                                          "args": {"text": "Celebrity news"}}]}]}}
    import json
    events, _engine = run_turn(db, settings, tid, "Suggest.",
                               [f"```spyglass-action\n{json.dumps(two)}\n```"])
    shown = next(e["proposal"] for e in events if e["type"] == "proposal")
    assert shown["intro"] == "Choose." and shown["button"] == "Put this in my profile"
    assert not shown["applied"] and shown["applied_steps"] == []
    flat = [i for g in shown["groups"] for i in g["items"]]
    assert [(i["index"], i["label"], i["selected"]) for i in flat] == [
        (0, "Leave out Robotics", True), (1, "Leave out Imaging", False),
        (2, "Leave out Celebrity news", True)]
    assert all(i["detail"] is None for i in flat)
    assert all(set(i) == {"index", "label", "detail", "selected"} for i in flat)
    assert "action" not in str(shown) and "args" not in str(shown)
    with Session(db) as session:
        row = session.get(AgentProposal, shown["id"])
        stored = [i for g in loads(row.groups) for i in g["items"]]
    assert stored[0]["action"] == "profile_add_avoid" and stored[0]["args"] == {"text": "Robotics"}
    assert thread_view(db, tid)["messages"][-1]["proposal"] == shown
    assert avoid_lines(db) == []


def test_items_that_may_not_be_offered_are_dropped_and_logged(caplog):
    caplog.set_level(logging.WARNING, logger="spyglass_service.radar.agents.proposals")
    parsed = parse_reply(proposal([
        avoid_item("Robotics"),
        {"label": "Brief at five", "selected": True, "action": "settings_set",
         "args": {"group": "brief", "values": {"radar_brief_time": "05:00"}}},
        {"label": "Read", "selected": True, "action": "profile_read", "args": {}},
        {"label": "Bad", "selected": True, "action": "profile_add_avoid", "args": {"tex": "x"}},
        {"label": "Ghost", "selected": True, "action": "no_such_action", "args": {}}]))
    checked = check_proposal(AGENTS["profile"], parsed.proposal)
    assert checked.item_count == 1
    assert checked.groups[0]["items"][0]["label"] == "Leave out Robotics"
    assert sorted(checked.dropped) == ["bad_inputs", "not_allowed", "not_write", "unknown"]
    assert caplog.text.count("Dropped an item of a proposal") == 4


def test_an_agent_may_not_offer_a_write_of_another_page(db, settings):
    parsed = parse_reply(proposal([avoid_item("Robotics")]))
    assert check_proposal(AGENTS["sources"], parsed.proposal).item_count == 0


def test_apply_runs_exactly_the_chosen_calls_once_in_order(db, settings):
    shown = offer(db, settings, [avoid_item("A"), avoid_item("B"), avoid_item("C"), avoid_item("D")])
    result = apply_proposal(db, settings, None, shown["id"], [2, 0, 2])
    assert result["applied"] is True
    assert [s["action"] for s in result["steps"]] == ["profile_add_avoid"] * 2
    assert all(s["ok"] and s["writes"] for s in result["steps"])
    assert avoid_lines(db) == ["A", "C"]
    assert [r.actor for r in write_log(db)] == ["profile agent", "profile agent"]
    stored = thread_view(db, new_thread_id(db, shown["id"]))["messages"][-1]["proposal"]
    assert stored["applied"] is True and stored["applied_steps"] == result["steps"]
    assert [i["selected"] for i in stored["groups"][0]["items"]] == [True, False, True, False]


def new_thread_id(db, proposal_id: int) -> int:
    """The conversation a proposal belongs to."""
    with Session(db) as session:
        return session.get(AgentProposal, proposal_id).thread_id


def test_a_second_apply_changes_nothing_and_returns_the_first_result(db, settings):
    shown = offer(db, settings, [avoid_item("A"), avoid_item("B")])
    first = apply_proposal(db, settings, None, shown["id"], [0])
    second = apply_proposal(db, settings, None, shown["id"], [0, 1])
    assert second == first
    assert avoid_lines(db) == ["A"] and len(write_log(db)) == 1


def test_two_applies_at_the_same_moment_write_once(db, settings, monkeypatch):
    shown = offer(db, settings, [avoid_item("A"), avoid_item("B")])
    real = profile_actions.save_profile

    def slow_save(session, doc):
        time.sleep(0.2)
        return real(session, doc)

    monkeypatch.setattr(profile_actions, "save_profile", slow_save)
    results: list[dict] = []
    start = threading.Barrier(2)

    def press():
        start.wait()
        results.append(apply_proposal(db, settings, None, shown["id"], [0, 1]))

    workers = [threading.Thread(target=press) for _ in range(2)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    assert results[0] == results[1]
    assert avoid_lines(db) == ["A", "B"] and len(write_log(db)) == 2


def test_applying_nothing_is_allowed_and_says_so(db, settings):
    shown = offer(db, settings, [avoid_item("A")])
    result = apply_proposal(db, settings, None, shown["id"], [])
    assert result == {"applied": True, "steps": [], "message": NOTHING_SELECTED}
    assert avoid_lines(db) == [] and write_log(db) == []
    stored = thread_view(db, new_thread_id(db, shown["id"]))["messages"][-1]["proposal"]
    assert stored["applied"] and stored["groups"][0]["items"][0]["selected"] is False


def test_an_index_outside_the_proposal_changes_nothing(db, settings):
    shown = offer(db, settings, [avoid_item("A")])
    with pytest.raises(ProposalChoiceError):
        apply_proposal(db, settings, None, shown["id"], [0, 5])
    assert avoid_lines(db) == []
    with Session(db) as session:
        assert session.get(AgentProposal, shown["id"]).applied is False


def test_an_unknown_proposal_is_not_found(db, settings):
    with pytest.raises(ProposalNotFound):
        apply_proposal(db, settings, None, 999, [0])


def test_apply_keeps_to_the_agents_list_even_if_the_store_was_changed(db, settings):
    shown = offer(db, settings, [avoid_item("A")])
    with Session(db) as session:
        row = session.get(AgentProposal, shown["id"])
        row.groups = dumps([{"label": "x", "items": [
            {"label": "x", "selected": True, "action": "settings_set",
             "args": {"group": "brief", "values": {"radar_brief_time": "05:00"}}}]}])
        session.add(row)
        session.commit()
    result = apply_proposal(db, settings, None, shown["id"], [0])
    assert result["steps"][0]["refused"] and write_log(db) == []


def test_a_failed_item_is_reported_in_the_message(db, settings):
    shown = offer(db, settings, [{"label": "Topic in a missing section", "selected": True,
                                  "action": "profile_remove_avoid", "args": {"text": "Not there"}},
                                 avoid_item("A")])
    assert [g["label"] for g in shown["groups"]] == ["Changes", "Remove"]
    result = apply_proposal(db, settings, None, shown["id"], [0, 1])
    assert [s["ok"] for s in result["steps"]] == [True, False]
    assert result["message"].startswith("Made 1 change.") and "could not be made" in result["message"]


def test_an_open_proposal_tells_the_model_the_choices_it_offered_switched_off():
    from types import SimpleNamespace

    from spyglass_service.radar.agents import prompt
    from spyglass_service.radar.models import AgentProposal, dumps

    row = AgentProposal(thread_id=1, agent="sources", groups=dumps([{"label": "Areas", "items": [
        {"label": "x", "selected": True, "action": "profile_add_section", "args": {"label": "Cells"},
         "options": {"details": ["Sodium-ion"]}}]}]))
    line = prompt._proposal_line(SimpleNamespace(proposal=row))
    # While the proposal is open, a new one must be able to offer the same choices again.
    assert "has not chosen yet" in line and "options" in line and "Sodium-ion" in line
    row.applied, row.selected, row.applied_steps = True, "[0]", dumps([{"ok": True}])
    assert "options" not in prompt._proposal_line(SimpleNamespace(proposal=row))
