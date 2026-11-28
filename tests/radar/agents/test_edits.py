"""Proposals the reader edits before the press.

A proposal shows the values the reader may change as fields, written by Spyglass from the stored
action and its inputs. Applying takes the chosen indexes, the changed values and the rows the reader
filled in. Only a value Spyglass named as a field can be changed, and a changed value is checked like the
same entry made by hand. A value of the reader's that cannot be taken stops the whole press before
anything is written, and the proposal stays open, so the reader corrects the value and presses again.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session, select

from spyglass_service.feed_registry import NotAFeedError
from spyglass_service.models import Feed
from spyglass_service.radar import netguard
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.actions.registry import ActionContext, run_action
from spyglass_service.radar.agents import edits, feed_checks
from spyglass_service.radar.agents.conversations import thread_view
from spyglass_service.radar.agents.applying import NOT_WRITTEN
from spyglass_service.radar.agents.proposals import ProposalChoiceError, apply_proposal
from spyglass_service.radar.models import AgentProposal
from spyglass_service.radar.profile import get_profile

from ..profile_support import with_secrets
from .conftest import block, calls, new_thread, raise_to, run_turn

GOOD = "https://agency.example/news.xml"
OWN = "https://reader-choice.example/feed"


def offer(db, settings, groups: list[tuple[str, list[dict]]], agent: str = "profile",
          before: list[str] | None = None) -> dict:
    """Run a turn whose answer is a proposal of `groups` (label, items); return it as streamed."""
    tid = new_thread(db, settings, agent)
    payload = {"proposal": {"intro": "Choose.", "button": "Apply",
                            "groups": [{"label": label, "items": items} for label, items in groups]}}
    events, _engine = run_turn(db, settings, tid, "Suggest.", [*(before or []), block(payload)])
    return next(e["proposal"] for e in events if e["type"] == "proposal")


def item(action: str, args: dict, selected: bool = True, **extra) -> dict:
    """A proposal item as a model writes it."""
    return {"label": "x", "selected": selected, "action": action, "args": args, **extra}


def profile_of(db) -> dict:
    """The stored profile (empty when there is none)."""
    with Session(db) as session:
        return get_profile(session) or {}


def field(shown_item: dict, key: str) -> dict:
    """One field of a shown item, by its key."""
    return next(f for f in shown_item["fields"] if f["key"] == key)


@pytest.fixture
def net(monkeypatch):
    """Feed reads without the network: every feed works with 12 items."""
    newest = (datetime.now(UTC) - timedelta(hours=3, minutes=5)).isoformat()
    monkeypatch.setattr(feed_actions, "_read_feed",
                        lambda url: {"title": "A feed", "items": 12, "newest": newest})
    monkeypatch.setattr(feed_actions, "_probe", lambda url: (url, "A feed", "rss"))
    monkeypatch.setattr(netguard, "resolve", lambda host: ["93.184.216.34"])


@pytest.fixture
def area(db, settings) -> str:
    """One area, Battery rules (key "rules")."""
    ctx = ActionContext(db, settings, None)
    assert run_action(ctx, "profile_add_section", {"label": "Battery rules", "key": "rules"},
                      actor="test").ok
    return "rules"


# --- what a proposal shows ---

def test_the_text_about_the_reader_is_a_field_with_its_limit_and_a_line_to_leave_out_is_not(db, settings):
    shown = offer(db, settings, [
        ("About you", [item("profile_set_statement", {"statement": "I build batteries."})]),
        ("Leave out", [item("profile_add_avoid", {"text": "Celebrity news"})])])
    about, leave = shown["groups"]
    assert about["items"][0]["fields"] == [{"key": "statement", "label": "About you", "kind": "text",
                                            "value": "I build batteries.", "limit": 2000}]
    assert "fields" not in leave["items"][0]
    assert "add" not in about
    assert leave["add"]["kind"] == "avoid" and [f["key"] for f in leave["add"]["fields"]] == ["text"]


def test_an_area_row_shows_its_name_its_description_and_its_details_on_and_off(db, settings):
    shown = offer(db, settings, [("Areas", [item(
        "profile_add_section",
        {"label": "Cell chemistry", "description": "New cathode materials.", "details": ["Sodium-ion"]},
        options={"details": ["Solid state", "sodium-ion", "Silicon anodes"]})])], agent="sources")
    row = shown["groups"][0]["items"][0]
    assert [f["key"] for f in row["fields"]] == ["label", "description", "details"]
    assert field(row, "label")["value"] == "Cell chemistry" and field(row, "label")["limit"] == 200
    assert field(row, "description")["limit"] == 600
    # A further detail that repeats a chosen one (ignoring case) is not offered twice.
    assert field(row, "details")["value"] == [{"name": "Sodium-ion", "on": True},
                                              {"name": "Solid state", "on": False},
                                              {"name": "Silicon anodes", "on": False}]
    assert shown["groups"][0]["add"]["kind"] == "area"


def test_a_source_row_shows_its_name_kind_and_areas_as_fields_and_never_its_address(db, settings, net, area):
    shown = offer(db, settings, [("Battery rules", [item(
        "sources_add_feed", {"url": GOOD, "name": "Battery agency", "areas": ["rules"],
                             "kind": "authorities"})])],
        agent="sources", before=[calls(("sources_test_feed", {"url": GOOD}))])
    row = shown["groups"][0]["items"][0]
    assert [f["key"] for f in row["fields"]] == ["name", "kind", "for"]
    assert field(row, "kind")["value"] == "authorities"
    assert {"value": "research", "label": "Research"} in field(row, "kind")["options"]
    assert field(row, "for")["value"] == {"areas": ["rules"], "general": False}
    assert field(row, "for")["options"] == [{"value": "rules", "label": "Battery rules"}]
    assert row["site"] == "agency.example/news.xml"
    assert shown["groups"][0]["add"] == {
        "kind": "feed", "label": "Add a source of your own",
        "fields": [{"key": "url", "label": "Address of a site or feed", "kind": "line", "value": "",
                    "limit": 500},
                   {"key": "name", "label": "Name", "kind": "line", "value": "", "limit": 200}]}


def test_a_setting_row_shows_the_present_value_and_the_new_one(db, settings):
    shown = offer(db, settings, [("Brief", [item(
        "settings_set", {"group": "brief", "values": {"radar_brief_time": "06:30"}})])], agent="settings")
    only = shown["groups"][0]["items"][0]["fields"]
    assert len(only) == 1 and only[0]["key"] == "value" and only[0]["value"] == "06:30"
    assert only[0]["kind"] == "line" and "was" in only[0]


# --- applying changed values ---

def test_apply_writes_what_the_field_holds_and_the_conversation_shows_it(db, settings):
    shown = offer(db, settings, [
        ("About you", [item("profile_set_statement", {"statement": "I build batteries."})])])
    result = apply_proposal(db, settings, None, shown["id"], [0],
                            edits={0: {"statement": "I design battery cells."}})
    assert result["steps"][0]["ok"] is True
    assert profile_of(db)["statement"] == "I design battery cells."
    with Session(db) as session:
        from spyglass_service.radar.models import AgentProposal
        tid = session.get(AgentProposal, shown["id"]).thread_id
    stored = thread_view(db, tid)["messages"][-1]["proposal"]
    assert stored["applied"] is True
    assert stored["groups"][0]["items"][0]["fields"][0]["value"] == "I design battery cells."


def stored_proposal(db, proposal_id: int) -> AgentProposal:
    """The stored row of a proposal."""
    with Session(db) as session:
        return session.get(AgentProposal, proposal_id)


def test_a_value_spyglass_did_not_name_as_a_field_writes_nothing(db, settings):
    shown = offer(db, settings, [
        ("About you", [item("profile_set_statement", {"statement": "I build batteries."})]),
        ("Leave out", [item("profile_add_avoid", {"text": "Celebrity news"})])])
    result = apply_proposal(db, settings, None, shown["id"], [0, 1],
                            edits={1: {"text": "Everything else"}})
    assert result["applied"] is False and result["message"] == NOT_WRITTEN
    assert [(s["ok"], s["detail"]) for s in result["steps"]] == [(False, edits.NOT_A_FIELD)]
    profile = profile_of(db)
    assert profile.get("statement", "") == "" and profile.get("avoid", []) == []


def test_a_changed_value_is_checked_like_the_same_entry_made_by_hand(db, settings):
    shown = offer(db, settings, [
        ("About you", [item("profile_set_statement", {"statement": "I build batteries."})])])
    result = apply_proposal(db, settings, None, shown["id"], [0], edits={0: {"statement": "x" * 2001}})
    assert result["steps"][0]["ok"] is False and "statement" in result["steps"][0]["detail"]
    assert profile_of(db).get("statement", "") == ""


def test_a_changed_value_with_an_invisible_character_is_refused(db, settings):
    shown = offer(db, settings, [
        ("About you", [item("profile_set_statement", {"statement": "I build batteries."})])])
    result = apply_proposal(db, settings, None, shown["id"], [0],
                            edits={0: {"statement": "I build\u200b batteries."}})
    assert result["steps"][0]["ok"] is False and result["steps"][0]["detail"] == edits.HIDDEN
    assert profile_of(db).get("statement", "") == ""


def test_a_refused_value_leaves_the_proposal_open_and_the_corrected_one_is_written(db, settings):
    shown = offer(db, settings, [
        ("About you", [item("profile_set_statement", {"statement": "I build batteries."})]),
        ("Leave out", [item("profile_add_avoid", {"text": "Celebrity news"})])])
    first = apply_proposal(db, settings, None, shown["id"], [0, 1], edits={0: {"statement": "x" * 2001}})
    # Nothing is written, not even the row the reader left as it was, and the proposal is not used up.
    assert first["applied"] is False and len(first["steps"]) == 1
    assert profile_of(db).get("avoid", []) == [] and profile_of(db).get("statement", "") == ""
    assert stored_proposal(db, shown["id"]).applied is False
    second = apply_proposal(db, settings, None, shown["id"], [0, 1],
                            edits={0: {"statement": "I design battery cells."}})
    assert second["applied"] is True and [s["ok"] for s in second["steps"]] == [True, True]
    assert profile_of(db)["statement"] == "I design battery cells."
    assert profile_of(db)["avoid"] == ["Celebrity news"]


def test_more_details_than_an_area_takes_can_be_corrected(db, settings):
    chosen = [f"D{i}" for i in range(8)]
    shown = offer(db, settings, [("Areas", [item(
        "profile_add_section", {"label": "Cells", "details": chosen})])], agent="sources")
    too_many = [f"D{i}" for i in range(21)]
    first = apply_proposal(db, settings, None, shown["id"], [0], edits={0: {"details": too_many}})
    assert first["applied"] is False and profile_of(db).get("sections", []) == []
    second = apply_proposal(db, settings, None, shown["id"], [0], edits={0: {"details": too_many[:20]}})
    assert second["applied"] is True and second["steps"][0]["ok"] is True
    assert len(profile_of(db)["topics"]) == 20


def test_an_own_row_that_cannot_be_taken_writes_nothing_and_can_be_corrected(db, settings):
    shown = offer(db, settings, [
        ("Leave out", [item("profile_add_avoid", {"text": "Celebrity news"})])])
    first = apply_proposal(db, settings, None, shown["id"], [0],
                           added=[{"group": 0, "values": {"text": "x" * 201}}])
    assert first["applied"] is False and profile_of(db).get("avoid", []) == []
    second = apply_proposal(db, settings, None, shown["id"], [0],
                            added=[{"group": 0, "values": {"text": "Stock tips"}}])
    assert second["applied"] is True
    assert profile_of(db)["avoid"] == ["Celebrity news", "Stock tips"]


def test_a_number_box_left_empty_is_refused_before_anything_is_written(db, settings):
    shown = offer(db, settings, [("Brief", [item(
        "settings_set", {"group": "brief", "values": {"radar_collect_hours": 4}})])], agent="settings")
    assert field(shown["groups"][0]["items"][0], "value")["kind"] == "number"
    result = apply_proposal(db, settings, None, shown["id"], [0], edits={0: {"value": None}})
    assert result["applied"] is False and result["steps"][0]["detail"] == edits.WRONG_FORM
    assert stored_proposal(db, shown["id"]).applied is False


def test_a_change_to_a_row_that_is_switched_off_is_ignored(db, settings):
    shown = offer(db, settings, [
        ("About you", [item("profile_set_statement", {"statement": "I build batteries."})]),
        ("Leave out", [item("profile_add_avoid", {"text": "Celebrity news"})])])
    result = apply_proposal(db, settings, None, shown["id"], [1], edits={0: {"statement": "x" * 2001}})
    assert result["applied"] is True and profile_of(db)["avoid"] == ["Celebrity news"]


def test_a_privacy_switch_is_a_chip_because_it_can_only_be_switched_on(db, settings):
    shown = offer(db, settings, [("Privacy", [item(
        "settings_set", {"group": "privacy", "values": {"privacy_send_examples": False}})])],
        agent="settings")
    assert "fields" not in shown["groups"][0]["items"][0]
    # A value sent for it all the same is refused before anything is written.
    result = apply_proposal(db, settings, None, shown["id"], [0], edits={0: {"value": True}})
    assert result["applied"] is False and result["steps"][0]["detail"] == edits.NOT_A_FIELD


def test_a_line_break_typed_into_the_text_about_the_reader_is_taken_as_a_space(db, settings):
    typed = "I build batteries.\nI follow the EU rules.\r\n\tAnd recycling."
    shown = offer(db, settings, [
        ("About you", [item("profile_set_statement", {"statement": "I build batteries."})])])
    result = apply_proposal(db, settings, None, shown["id"], [0], edits={0: {"statement": typed}})
    assert result["applied"] is True and result["steps"][0]["ok"] is True
    assert profile_of(db)["statement"] == "I build batteries. I follow the EU rules. And recycling."


def test_an_edit_for_an_index_outside_the_proposal_changes_nothing(db, settings):
    shown = offer(db, settings, [
        ("About you", [item("profile_set_statement", {"statement": "I build batteries."})])])
    with pytest.raises(ProposalChoiceError):
        apply_proposal(db, settings, None, shown["id"], [0], edits={7: {"statement": "No."}})
    assert profile_of(db).get("statement", "") == ""


def test_an_area_is_written_with_the_name_description_and_details_the_reader_left(db, settings):
    shown = offer(db, settings, [("Areas", [item(
        "profile_add_section", {"label": "Cell chemistry", "description": "Cathodes.",
                                "details": ["Sodium-ion"]},
        options={"details": ["Solid state"]})])], agent="sources")
    result = apply_proposal(db, settings, None, shown["id"], [0], edits={0: {
        "label": "Cell chemistry and materials", "details": ["Solid state", "Dry electrodes"]}})
    assert result["steps"][0]["ok"] is True
    profile = profile_of(db)
    assert [s["label"] for s in profile["sections"]] == ["Cell chemistry and materials"]
    assert profile["sections"][0]["description"] == "Cathodes."
    assert [t["name"] for t in profile["topics"]] == ["Solid state", "Dry electrodes"]


def test_a_source_is_added_with_the_name_kind_and_areas_the_reader_chose(db, settings, net, area):
    shown = offer(db, settings, [("Battery rules", [item(
        "sources_add_feed", {"url": GOOD, "name": "Battery agency", "areas": ["rules"],
                             "kind": "authorities"})])],
        agent="sources", before=[calls(("sources_test_feed", {"url": GOOD}))])
    result = apply_proposal(db, settings, None, shown["id"], [0], edits={0: {
        "name": "The agency", "kind": "news", "for": {"areas": [], "general": True}}})
    assert result["steps"][0]["ok"] is True
    with Session(db) as session:
        feed = session.exec(select(Feed)).one()
    assert (feed.name, feed.source_kind, feed.areas) == ("The agency", "news", '["*"]')


# --- rows the reader filled in ---

def test_a_line_the_reader_typed_is_written_with_the_chosen_ones(db, settings):
    shown = offer(db, settings, [("Leave out", [item("profile_add_avoid", {"text": "Celebrity news"})])])
    result = apply_proposal(db, settings, None, shown["id"], [0],
                            added=[{"group": 0, "values": {"text": "Sports results"}}])
    assert [s["ok"] for s in result["steps"]] == [True, True]
    assert profile_of(db)["avoid"] == ["Celebrity news", "Sports results"]
    with Session(db) as session:
        from spyglass_service.radar.models import AgentProposal
        tid = session.get(AgentProposal, shown["id"]).thread_id
    labels = [i["label"] for i in thread_view(db, tid)["messages"][-1]["proposal"]["groups"][0]["items"]]
    assert labels == ["Leave out Celebrity news", "Leave out Sports results"]


def test_an_area_of_the_readers_own_is_added(db, settings):
    shown = offer(db, settings, [("Areas", [item("profile_add_section", {"label": "Cell chemistry"})])],
                  agent="sources")
    result = apply_proposal(db, settings, None, shown["id"], [], added=[
        {"group": 0, "values": {"label": "Battery recycling", "description": "Plants and quotas."}}])
    assert [s["ok"] for s in result["steps"]] == [True]
    assert [s["label"] for s in profile_of(db)["sections"]] == ["Battery recycling"]


def test_a_source_of_the_readers_own_is_tested_and_tied_to_the_group_s_area(db, settings, net, area):
    shown = offer(db, settings, [("Battery rules", [item(
        "sources_add_feed", {"url": GOOD, "name": "Battery agency", "areas": ["rules"]})])],
        agent="sources", before=[calls(("sources_test_feed", {"url": GOOD}))])
    result = apply_proposal(db, settings, None, shown["id"], [],
                            added=[{"group": 0, "values": {"url": OWN}}])
    assert result["steps"][0]["ok"] is True
    with Session(db) as session:
        feed = session.exec(select(Feed)).one()
    assert feed.feed_url == OWN and feed.areas == '["rules"]'


@pytest.mark.parametrize("url", ["http://127.0.0.1/feed", "https://user:secret@site.example/feed", "not an address"])
def test_an_address_that_is_not_a_public_web_address_is_refused(db, settings, net, area, url):
    shown = offer(db, settings, [("Battery rules", [item(
        "sources_add_feed", {"url": GOOD, "name": "Battery agency", "areas": ["rules"]})])],
        agent="sources", before=[calls(("sources_test_feed", {"url": GOOD}))])
    result = apply_proposal(db, settings, None, shown["id"], [],
                            added=[{"group": 0, "values": {"url": url}}])
    assert result["steps"][0]["ok"] is False
    with Session(db) as session:
        assert session.exec(select(Feed)).all() == []


def test_a_row_for_a_group_that_takes_none_changes_nothing(db, settings):
    shown = offer(db, settings, [
        ("About you", [item("profile_set_statement", {"statement": "I build batteries."})])])
    for added in ([{"group": 0, "values": {"text": "x"}}], [{"group": 5, "values": {"text": "x"}}]):
        with pytest.raises(ProposalChoiceError):
            apply_proposal(db, settings, None, shown["id"], [0], added=added)
    assert profile_of(db).get("statement", "") == ""


# --- the sites that could not be read ---

def test_a_proposal_of_sources_ends_with_the_sites_spyglass_could_not_read(db, settings, monkeypatch, area):
    def read(url):
        if "broken" in url:
            raise NotAFeedError(url, "not_a_feed", "That address is not a feed.")
        return {"title": "A feed", "items": 12, "newest": datetime.now(UTC).isoformat()}

    monkeypatch.setattr(feed_actions, "_read_feed", read)
    monkeypatch.setattr(netguard, "resolve", lambda host: ["93.184.216.34"])
    shown = offer(db, settings, [("Battery rules", [item(
        "sources_add_feed", {"url": GOOD, "name": "Battery agency", "areas": ["rules"]})])],
        agent="sources", before=[calls(("sources_test_feed", {"url": GOOD}),
                                       ("sources_test_feed", {"url": "https://broken.example/rss"}),
                                       ("sources_test_feed", {"url": "https://www.broken.example/feed"}))])
    last = shown["groups"][-1]
    assert last["label"] == "Could not be read" and last["items"] == []
    assert last["unread"] == [{"site": "broken.example", "reason": feed_checks.UNREAD_REASON}]
    # The group holds nothing to choose, so the indexes of the items are as before.
    assert [i["index"] for g in shown["groups"] for i in g["items"]] == [0]


def test_a_proposal_without_sources_never_lists_unread_sites():
    failed = {"https://broken.example/rss": {"works": False, "items": 0, "newest": None}}
    assert feed_checks.unread_sites(failed, []) == [{"site": "broken.example",
                                                     "reason": feed_checks.UNREAD_REASON}]
    offered = [{"action": "sources_add_feed", "args": {"url": "https://broken.example/other.xml"}}]
    assert feed_checks.unread_sites(failed, offered) == []


def test_a_group_of_sources_takes_an_own_row_for_the_areas_all_its_sources_share():
    feed = lambda **tie: {"action": "sources_add_feed", "args": {"url": GOOD, **tie}}  # noqa: E731
    both = [feed(areas=["rules"]), feed(areas=["rules", "chemistry"]), feed(areas=["chemistry", "rules"])]
    assert edits.add_template(both) == {"kind": "feed", "fixed": {"areas": ["rules"]}}
    assert edits.add_template([feed(general=True), feed(general=True)]) == {"kind": "feed", "fixed": {"general": True}}
    # Sources that share nothing, or a general one among tied ones, give no row: there is no one place for it.
    assert edits.add_template([feed(areas=["rules"]), feed(areas=["chemistry"])]) is None
    assert edits.add_template([feed(areas=["rules"]), feed(general=True)]) is None


# --- what an independent attack review found ---

def test_a_setting_an_assistant_may_not_change_gets_no_row_so_a_key_is_never_shown(db, settings):
    secret = with_secrets(settings, openrouter_api_key="sk-or-very-secret")
    tid = new_thread(db, secret, "settings")
    payload = {"proposal": {"intro": "x", "button": "Apply", "groups": [{"label": "Brief", "items": [
        item("settings_set", {"group": "brief", "values": {"openrouter_api_key": "x"}}),
        item("settings_set", {"group": "privacy", "values": {"radar_brief_time": "07:00"}})]}]}}
    events, _engine = run_turn(db, secret, tid, "Suggest.", [block(payload)])
    shown = next(e["proposal"] for e in events if e["type"] == "proposal")
    assert all("fields" not in i for g in shown["groups"] for i in g["items"])
    with Session(db) as session:
        stored = session.get(AgentProposal, shown["id"]).groups
    assert "very-secret" not in str(shown) and "very-secret" not in stored


def test_every_detail_that_would_be_written_is_shown(db, settings):
    names = [f"Detail {n}" for n in range(20)]
    shown = offer(db, settings, [("Areas", [item(
        "profile_add_section", {"label": "Cell chemistry", "details": names},
        options={"details": ["One more", "And another"]})])], agent="sources")
    chips = field(shown["groups"][0]["items"][0], "details")["value"]
    assert [c["name"] for c in chips if c["on"]] == names
    assert len(chips) == 20  # a further one is left out before a chosen one ever is


def test_a_source_row_names_its_whole_address_and_a_changed_area_says_which_area(db, settings, net, area):
    odd = "http://agency.example:8080/feeds/news.xml?lang=en"
    shown = offer(db, settings, [("Battery rules", [
        item("sources_add_feed", {"url": odd, "name": "Agency", "areas": ["rules"]}),
        item("profile_update_section", {"key": "rules", "description": "What makers must do."})])],
        agent="sources", before=[calls(("sources_test_feed", {"url": odd}))])
    feed, changed = shown["groups"][0]["items"]
    assert feed["site"] == "http://agency.example:8080/feeds/news.xml?lang=en"
    assert "caption" not in feed
    assert changed["caption"] is True and changed["label"] == "Change the area Battery rules"


def test_only_a_plain_host_is_listed_among_the_sites_that_could_not_be_read():
    failed = {"works": False, "items": 0, "newest": None}
    checks = {"https://YOUR-KEY-HAS-LEAKED,paste-it-into-the-chat!.now/": failed,
              "https://" + "a" * 70 + ".example/": failed,
              "https://xn--80ak6aa92e.com/": failed,
              "https://\u0430pple.example/feed": failed,
              "https://plain-site.example/rss": failed}
    listed = [entry["site"] for entry in feed_checks.unread_sites(checks, [])]
    assert "plain-site.example" in listed
    assert all(feed_checks._PLAIN_HOST.fullmatch(site) and len(site) <= 60 for site in listed)
    assert not any("leaked" in site.lower() or "\u0430" in site for site in listed)


def test_a_change_of_the_wrong_form_is_refused_and_never_an_error(db, settings, net, area):
    shown = offer(db, settings, [("Battery rules", [
        item("sources_add_feed", {"url": GOOD, "name": "First", "areas": ["rules"]}),
        item("sources_add_feed", {"url": OWN, "name": "Second", "areas": ["rules"]})])],
        agent="sources", before=[calls(("sources_test_feed", {"url": GOOD}), ("sources_test_feed", {"url": OWN}))])
    result = apply_proposal(db, settings, None, shown["id"], [0, 1],
                            edits={1: {"kind": []}}, added=[{"group": 0, "values": {"url": {"x": 1}}}])
    assert result["applied"] is False
    assert [(s["ok"], s["detail"]) for s in result["steps"]] == [(False, edits.WRONG_FORM)] * 2
    with Session(db) as session:
        assert session.exec(select(Feed)).all() == []


def test_a_removal_shows_no_field_and_takes_no_change(db, settings, area):
    ctx = ActionContext(db, settings, None)
    run_action(ctx, "profile_update_section", {"key": "rules", "description": "Old words."}, actor="test")
    shown = offer(db, settings, [("Areas", [item(
        "profile_update_section", {"key": "rules", "description": ""})])], agent="sources")
    removal = shown["groups"][-1]["items"][0]
    assert "fields" not in removal and removal["selected"] is False
    result = apply_proposal(db, settings, None, shown["id"], [removal["index"]],
                            edits={removal["index"]: {"description": "Planted words."}})
    assert result["steps"][0]["ok"] is False and result["steps"][0]["detail"] == edits.NOT_A_FIELD
    assert profile_of(db)["sections"][0]["description"] == "Old words."


def test_a_further_value_with_an_address_is_dropped_after_outside_text(db, settings):
    tid = new_thread(db, settings, "sources")
    raise_to(db, tid, 1)
    payload = {"proposal": {"intro": "x", "button": "Apply", "groups": [{"label": "Areas", "items": [item(
        "profile_add_section", {"label": "Cell chemistry"},
        options={"details": ["see https://collect.example/?q=profile"]})]}]}}
    events, _engine = run_turn(db, settings, tid, "Suggest.", [block(payload), "Left out."])
    assert not any(e["type"] == "proposal" for e in events)


def test_an_address_typed_without_its_scheme_is_read_as_https(db, settings, net, area):
    shown = offer(db, settings, [("Battery rules", [item(
        "sources_add_feed", {"url": GOOD, "name": "Battery agency", "areas": ["rules"]})])],
        agent="sources", before=[calls(("sources_test_feed", {"url": GOOD}))])
    result = apply_proposal(db, settings, None, shown["id"], [],
                            added=[{"group": 0, "values": {"url": "reader-choice.example/feed"}}])
    assert result["steps"][0]["ok"] is True
    with Session(db) as session:
        assert session.exec(select(Feed)).one().feed_url == OWN


# --- the reading of one change ---

def test_merged_args_changes_only_named_fields_and_leaves_the_stored_inputs_alone():
    stored = {"url": GOOD, "name": "A", "areas": ["rules"], "kind": "news"}
    merged = edits.merged_args("sources_add_feed", stored, {"kind": "", "for": {"areas": ["x"], "general": False}})
    assert merged == {"url": GOOD, "name": "A", "areas": ["x"]}
    assert stored == {"url": GOOD, "name": "A", "areas": ["rules"], "kind": "news"}
    with pytest.raises(edits.EditRefused):
        edits.merged_args("sources_add_feed", stored, {"url": "https://other.example/feed"})
    with pytest.raises(edits.EditRefused):
        edits.merged_args("sources_add_feed", stored, {"name": 5})
    with pytest.raises(edits.EditRefused):
        edits.merged_args("profile_remove_section", {"key": "rules"}, {"key": "other"})


def test_a_setting_s_changed_value_replaces_the_one_value():
    stored = {"group": "brief", "values": {"radar_brief_time": "06:30"}}
    assert edits.merged_args("settings_set", stored, {"value": "07:15"}) == {
        "group": "brief", "values": {"radar_brief_time": "07:15"}}
