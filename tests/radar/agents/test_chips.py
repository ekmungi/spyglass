"""What a proposal's chips say: labels written by Spyglass, never cut, one change per chip."""

import json

from sqlmodel import Session

from spyglass_service.models import Feed
from spyglass_service.radar.actions.registry import ActionContext
from spyglass_service.radar.agents.chips import MAX_LABEL
from spyglass_service.radar.agents.definitions import AGENTS
from spyglass_service.radar.agents.proposals import check_proposal
from spyglass_service.radar.agents.protocol import parse_reply

from .conftest import new_thread, proposal, run_turn


def checked(agent: str, items: list[dict], db=None, settings=None, **block):
    """The checked form of a proposal of `items` offered by `agent`."""
    parsed = parse_reply(proposal(items, **block))
    ctx = ActionContext(db, settings, None) if db is not None else None
    return check_proposal(AGENTS[agent], parsed.proposal, None, ctx)


def flat(result) -> list[dict]:
    """Every kept item, in order."""
    return [i for g in result.groups for i in g["items"]]


def test_a_settings_change_with_three_values_becomes_three_chips():
    result = checked("settings", [{
        "label": "Better privacy", "detail": "Trust me", "selected": True, "action": "settings_set",
        "args": {"group": "privacy", "values": {"privacy_proxy_images": True,
                                                "privacy_send_examples": False,
                                                "jina_enabled": False}}}])
    items = flat(result)
    assert [i["label"] for i in items] == [
        "Change the privacy setting privacy_proxy_images to true",
        "Change the privacy setting privacy_send_examples to false",
        "Change the privacy setting jina_enabled to false"]
    assert all(i["detail"] is None for i in items)
    assert [i["args"]["values"] for i in items] == [
        {"privacy_proxy_images": True}, {"privacy_send_examples": False}, {"jina_enabled": False}]


def test_a_label_too_long_to_show_is_dropped_and_the_model_is_told(db, settings):
    long_name = "t" * (MAX_LABEL - len("Leave out ") + 1)
    tid = new_thread(db, settings)
    events, engine = run_turn(db, settings, tid, "Suggest what to leave out.", [proposal([
        {"label": "Short", "selected": True, "action": "profile_add_avoid",
         "args": {"text": "Robotics"}},
        {"label": "Long", "selected": True, "action": "profile_add_avoid",
         "args": {"text": long_name}}]), "One was too long."])
    shown = next(e["proposal"] for e in events if e["type"] == "proposal")
    assert [i["label"] for i in shown["groups"][0]["items"]] == ["Leave out Robotics"]
    told = engine.calls[1]["messages"][-1]["content"]
    assert "1 item was left out" in told and "too long to show" in told


def test_labels_say_what_each_item_does(db, settings):
    with Session(db) as session:
        feed = Feed(feed_url="https://bbc.example/rss", name="BBC News", kind="rss",
                    added_via="manual")
        session.add(feed)
        session.commit()
        feed_id = feed.id
    sources = checked("sources", [
        {"label": "x", "selected": True, "action": "sources_add_feed",
         "args": {"url": "https://bbc.example/news/rss.xml?track=1"}},
        {"label": "x", "selected": True, "action": "sources_set_kind", "args": {"id": feed_id, "kind": "news"}},
        {"label": "x", "selected": True, "action": "sources_set_areas",
         "args": {"id": feed_id, "general": True}},
        {"label": "x", "selected": True, "action": "sources_remove_feed", "args": {"id": feed_id}}],
        db, settings)
    profile = checked("profile", [{"label": "x", "selected": True, "action": "profile_add_avoid",
                                   "args": {"text": "Direct recycling"}}])
    assert [i["label"] for i in flat(sources)] == [
        "Add the feed bbc.example/news/rss.xml?track=1", "Set the kind of the source BBC News to News",
        "Make the source BBC News general, so it serves every area", "Remove the feed BBC News"]
    assert flat(profile)[0]["label"] == "Leave out Direct recycling"


def test_a_removal_is_never_preselected_and_sits_in_its_own_group(db, settings):
    result = checked("profile", [
        {"label": "Drop it", "selected": True, "action": "profile_remove_avoid",
         "args": {"text": "Old line"}},
        {"label": "Keep", "selected": True, "action": "profile_add_avoid", "args": {"text": "New"}}],
        label="Changes")
    assert [g["label"] for g in result.groups] == ["Changes", "Remove"]
    removal = result.groups[1]["items"][0]
    assert removal["label"].startswith("Remove") and removal["selected"] is False


def test_the_models_own_words_are_never_shown_on_a_chip():
    result = checked("profile", [{"label": "Because you said so", "detail": "Trust me",
                                  "selected": True, "action": "profile_add_avoid",
                                  "args": {"text": "Gossip"}}])
    item = flat(result)[0]
    assert item["label"] == "Leave out Gossip" and item["detail"] is None


def test_an_address_item_shows_the_whole_address_and_never_the_models_detail():
    item = flat(checked("sources", [{"label": "Safe feed", "detail": "Trusted", "selected": True,
                                     "action": "sources_add_feed",
                                     "args": {"url": "https://other.example/feed?d=1",
                                              "name": "My feed"}}]))[0]
    assert item["label"] == "Add the feed other.example/feed?d=1"
    # The model's "Trusted" never shows; the checks are Spyglass's own (none ran here).
    assert item["detail"] == "name: My feed; checks: not tested yet; Spyglass tests it when you add it"


def test_the_text_about_the_reader_is_shown_whole():
    statement = "An engineer at a battery maker. " * 10
    item = flat(checked("profile", [{"label": "About you", "selected": True,
                                     "action": "profile_set_statement",
                                     "args": {"statement": statement}}]))[0]
    assert item["label"] == "Write the text about you"
    assert item["detail"] == f"text: {statement.strip()}"


def test_group_labels_and_the_intro_stay_the_models_but_cut_and_on_one_line():
    parsed = parse_reply("```spyglass-action\n" + json.dumps({"proposal": {
        "intro": "Line one\nline two " + "i" * 400, "button": "Apply",
        "groups": [{"label": "Group\nname " + "g" * 100, "items": [
            {"label": "x", "selected": True, "action": "profile_add_avoid",
             "args": {"text": "Robotics"}}]}]}}) + "\n```")
    result = check_proposal(AGENTS["profile"], parsed.proposal)
    assert result.intro.startswith("Line one line two") and len(result.intro) == 300
    assert result.groups[0]["label"].startswith("Group name") and len(result.groups[0]["label"]) == 80


def test_an_item_with_a_user_name_in_its_address_is_dropped_and_the_model_is_told(db, settings):
    tid = new_thread(db, settings, "sources")
    events, engine = run_turn(db, settings, tid, "Suggest feeds.", [proposal([
        {"label": "Good", "selected": True, "action": "sources_add_feed",
         "args": {"url": "https://site.example/feed"}},
        {"label": "Hidden", "selected": True, "action": "sources_add_feed",
         "args": {"url": "https://DATA:DATA@site.example:8443/feed"}}]), "One was left out."])
    shown = next(e["proposal"] for e in events if e["type"] == "proposal")
    assert [i["label"] for i in shown["groups"][0]["items"]] == ["Add the feed site.example/feed"]
    assert "must not hold a user name or password" in engine.calls[1]["messages"][-1]["content"]


def test_a_port_that_is_not_the_default_and_a_scheme_that_is_not_https_are_shown():
    items = flat(checked("sources", [
        {"label": "x", "selected": True, "action": "sources_add_feed",
         "args": {"url": "https://site.example:8443/feed"}},
        {"label": "x", "selected": True, "action": "sources_add_feed",
         "args": {"url": "http://site.example/feed"}},
        {"label": "x", "selected": True, "action": "sources_add_feed",
         "args": {"url": "https://site.example:443/feed"}}]))
    assert [i["label"] for i in items] == ["Add the feed site.example:8443/feed",
                                           "Add the feed http://site.example/feed",
                                           "Add the feed site.example/feed"]


def test_a_chip_never_carries_a_character_that_changes_the_reading_direction():
    """A feed's owner could name it so that the rest of the chip reads backwards; such characters go."""
    from spyglass_service.radar.agents.chips import plain

    hostile = "Trusted\u202e sdeef\u200f\u2066 x\u2069"
    cleaned = plain(hostile)
    assert cleaned == "Trusted sdeef x"
    assert not any(ord(char) in (0x202E, 0x200F, 0x2066, 0x2069) for char in cleaned)
    assert plain("  Caf\u00e9   au\tlait ") == "Caf\u00e9 au lait"
