"""How an open proposal stands in the reader's window when they send a message.

The reader's switches, changed values and own rows travel with the message and reach the model as
one fenced line for that turn. Nothing of it is written, a choice that does not fit the newest open
proposal is left out without an error, and an open proposal's own texts reach the model whole.
"""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from spyglass_service.radar.agents.conversations import conversation_token
from spyglass_service.radar.agents.loop import run_agent_turn
from spyglass_service.radar.agents.proposals import apply_proposal
from spyglass_service.radar.agents.standin import StandInEngine
from spyglass_service.radar.agents.standing import NOTE, standing_choice
from spyglass_service.radar.api import agents as agents_api
from spyglass_service.radar.models import AgentProposal
from spyglass_service.radar.profile import get_profile

from .conftest import block, calls, new_thread, run_turn
from .test_edits import GOOD, OWN, area, item, net  # noqa: F401 -- `area` and `net` are fixtures

PREFIX = "/api/radar"


def offer_in(db, settings, groups: list[tuple[str, list[dict]]], agent: str = "profile",
             before: list[str] | None = None) -> tuple[int, int]:
    """Run a turn whose answer is a proposal of `groups`; return (conversation id, proposal id)."""
    tid = new_thread(db, settings, agent)
    payload = {"proposal": {"intro": "Choose.", "button": "Apply",
                            "groups": [{"label": label, "items": items} for label, items in groups]}}
    events, _engine = run_turn(db, settings, tid, "Suggest.", [*(before or []), block(payload)])
    return tid, next(e["proposal"]["id"] for e in events if e["type"] == "proposal")


def asked_with(db, settings, tid: int, words: str, choice: dict | None) -> str:
    """Send `words` with the standing `choice`; return the reader's turn as the model received it."""
    engine = StandInEngine(["Noted."])
    list(run_agent_turn(db, settings, None, tid, words, [], engine=engine, open_choice=choice))
    return engine.calls[0]["messages"][-1]["content"]


def areas(db, settings) -> tuple[int, int]:
    """An open proposal of two areas, the second one switched off; (conversation id, proposal id)."""
    return offer_in(db, settings, [("Areas", [
        item("profile_add_section", {"label": "Cell chemistry", "description": "Cathodes.",
                                     "details": ["Sodium-ion"]}, options={"details": ["Solid state"]}),
        item("profile_add_section", {"label": "Battery rules"}, selected=False)])], agent="sources")


def test_the_readers_changes_reach_the_model_with_the_next_message_and_nothing_is_written(db, settings):
    tid, pid = areas(db, settings)
    sent = asked_with(db, settings, tid, "Add recycling too.", {
        "id": pid, "selected": [0, 1],
        "edits": {0: {"label": "Cell chemistry and materials", "details": ["Solid state", "Dry electrodes"]}},
        "added": [{"group": 0, "values": {"label": "Raw materials"}}]})
    assert sent.startswith("Add recycling too.\n\n" + NOTE)
    line = sent.split(NOTE)[1]
    assert "1. changed by the reader to profile_add_section" in line
    assert '"Cell chemistry and materials"' in line and '"Dry electrodes"' in line and "Sodium-ion" not in line
    assert "2. switched on by the reader" in line
    assert 'added by the reader: profile_add_section {"label": "Raw materials"}' in line
    with Session(db) as session:
        assert get_profile(session) is None and session.get(AgentProposal, pid).applied is False


def test_only_what_the_reader_changed_is_named_and_an_untouched_proposal_adds_nothing(db, settings):
    tid, pid = areas(db, settings)
    off = asked_with(db, settings, tid, "More, please.", {"id": pid, "selected": [], "edits": {}, "added": []})
    assert off.split(NOTE)[1].count("by the reader") == 1 and "1. switched off by the reader" in off
    same = {"id": pid, "selected": [0], "edits": {}, "added": []}
    assert asked_with(db, settings, tid, "More, please.", same) == "More, please."
    assert asked_with(db, settings, tid, "More, please.", None) == "More, please."


@pytest.mark.parametrize("choice", [
    {"id": 999_999, "selected": []},                          # no such proposal
    {"id": 0, "selected": [5]},                               # an index outside the proposal (id set below)
    {"id": 0, "selected": [], "edits": {7: {"label": "x"}}},  # a change outside it
    {"id": 0, "selected": [0], "added": [{"group": 3, "values": {"label": "x"}}]},  # a row outside it
])
def test_a_choice_that_does_not_fit_the_open_proposal_is_left_out_and_the_message_is_answered(
        db, settings, choice):
    tid, pid = areas(db, settings)
    choice = {**choice, "id": choice["id"] or pid}
    assert asked_with(db, settings, tid, "More, please.", choice) == "More, please."


def test_a_change_an_apply_would_refuse_is_left_out(db, settings):
    tid, pid = areas(db, settings)
    token = conversation_token(db, tid)
    hidden = {"id": pid, "selected": [0], "edits": {0: {"label": "Cell​chemistry"}}}
    not_a_field = {"id": pid, "selected": [0], "edits": {0: {"key": "other"}}}
    wrong_form = {"id": pid, "selected": [0], "edits": {0: {"details": "Solid state"}}}
    for choice in (hidden, not_a_field, wrong_form):
        assert standing_choice(db, tid, token, choice) is None
    empty_row = {"id": pid, "selected": [0], "added": [{"group": 0, "values": {"description": "No name."}}]}
    assert standing_choice(db, tid, token, empty_row) is None


def test_an_applied_or_replaced_proposal_takes_no_standing_choice(db, settings):
    tid, pid = areas(db, settings)
    token = conversation_token(db, tid)
    choice = {"id": pid, "selected": []}
    assert standing_choice(db, tid, token, choice) is not None
    assert standing_choice(db, tid, "another-conversation", choice) is None
    apply_proposal(db, settings, None, pid, [0])
    assert standing_choice(db, tid, token, choice) is None


def test_a_text_the_reader_rewrote_reaches_the_model_whole_and_so_does_the_open_draft(db, settings):
    draft, rewritten = "A process engineer. " * 30, "I build cell factories. " * 30
    tid, pid = offer_in(db, settings, [("About you", [item("profile_set_statement", {"statement": draft})])])
    engine = StandInEngine(["Noted."])
    list(run_agent_turn(db, settings, None, tid, "Shorter, please.", [], engine=engine,
                        open_choice={"id": pid, "selected": [0], "edits": {0: {"statement": rewritten}}}))
    earlier, asked = (m["content"] for m in engine.calls[0]["messages"][-2:])
    # The open draft is given whole (it was cut to 200 characters), and so is the reader's version.
    assert draft.strip() in earlier and rewritten.strip() in asked


def test_an_address_typed_into_an_own_row_counts_as_written_by_the_reader(db, settings, net, area):  # noqa: F811
    tid, pid = offer_in(db, settings, [("Battery rules", [item(
        "sources_add_feed", {"url": GOOD, "name": "Battery agency", "areas": ["rules"]})])],
        agent="sources", before=[calls(("sources_test_feed", {"url": GOOD}))])
    choice = {"id": pid, "selected": [0], "added": [{"group": 0, "values": {"url": OWN}}]}
    stands = standing_choice(db, tid, conversation_token(db, tid), choice)
    assert stands.addresses == (OWN,) and f'"url": "{OWN}"' in stands.note
    # The new proposal may keep the reader's row: its address is not dropped as one nobody gave.
    again = block({"proposal": {"intro": "Choose.", "button": "Add sources", "groups": [{
        "label": "Battery rules", "items": [
            item("sources_add_feed", {"url": GOOD, "name": "Battery agency", "areas": ["rules"]}),
            item("sources_add_feed", {"url": OWN, "areas": ["rules"]})]}]}})
    def sites(open_choice: dict | None) -> tuple[int, list[str]]:
        """Ask for the proposal again; return (its id, the sites it offers)."""
        events = list(run_agent_turn(db, settings, None, tid, "Keep mine too.", [],
                                     engine=StandInEngine([again, "Left one out."]), open_choice=open_choice))
        shown = next(e["proposal"] for e in events if e["type"] == "proposal")
        return shown["id"], [i["site"] for i in shown["groups"][0]["items"]]

    plain = [GOOD.removeprefix("https://"), OWN.removeprefix("https://")]
    newer, without = sites(None)
    assert without == plain[:1]  # nobody gave the second address, so it is dropped
    assert sites({**choice, "id": newer})[1] == plain


def client_for(db, settings, replies: list[str]) -> tuple[TestClient, StandInEngine]:
    """A client on an app with the agents' router and a stand-in engine."""
    app = FastAPI()
    app.include_router(agents_api.router, prefix=PREFIX)
    app.state.engine, app.state.settings = db, settings
    app.state.agent_engine = StandInEngine(replies)
    return TestClient(app), app.state.agent_engine


def test_the_message_address_takes_the_standing_choice_and_refuses_a_malformed_one(db, settings):
    tid, pid = areas(db, settings)
    client, engine = client_for(db, settings, ["Noted."])
    url = f"{PREFIX}/agents/threads/{tid}/messages"
    bad_index = {"content": "More.", "open_proposal": {"id": pid, "selected": [0], "edits": {"x": {}}}}
    unknown = {"content": "More.", "open_proposal": {"id": pid, "selected": [0], "more": 1}}
    too_large = {"content": "More.", "open_proposal": {
        "id": pid, "selected": [0], "edits": {"0": {"label": "x" * 70_000}}}}
    assert client.post(url, json=bad_index).status_code == 422
    assert client.post(url, json=unknown).status_code == 422
    assert client.post(url, json=too_large).status_code == 413
    assert engine.calls == []
    sent = client.post(url, json={"content": "More.", "open_proposal": {
        "id": pid, "selected": [0], "edits": {"0": {"label": "Cells"}}, "added": []}})
    assert sent.status_code == 200 and json.loads(sent.text.splitlines()[0][5:])
    assert '1. changed by the reader to profile_add_section {"label": "Cells"' in (
        engine.calls[0]["messages"][-1]["content"])
