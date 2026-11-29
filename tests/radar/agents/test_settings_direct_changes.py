"""The Settings assistant changes a setting directly only on the reader's own words.

A new conversation has seen no text from outside, so the stricter rules for later levels do not
apply yet. A model that changes a setting nobody asked for must still be refused there. That
matters most for the retention, because a lower one deletes stored text sooner.
"""

from spyglass_service.radar.agents.rules import NOT_NAMED

from .conftest import calls, new_thread, run_turn


def steps_of(events) -> list[dict]:
    """The steps of a stream."""
    return [e["step"] for e in events if e["type"] == "step"]


def test_a_change_the_reader_did_not_name_is_refused_in_a_new_conversation(db, settings):
    before = settings.radar_brief_time
    tid = new_thread(db, settings, "settings")
    events, _engine = run_turn(db, settings, tid, "Hello, what can you do?", [
        calls(("settings_set", {"group": "brief", "values": {"radar_brief_time": "05:15"}})),
        "I can change the settings of this page."])
    step = steps_of(events)[0]
    assert step["refused"] and step["detail"] == NOT_NAMED
    assert settings.radar_brief_time == before


def test_a_lower_retention_nobody_asked_for_is_refused_in_a_new_conversation(db, settings):
    settings.radar_retention_days = 0  # keep stored text for good
    tid = new_thread(db, settings, "settings")
    events, _engine = run_turn(db, settings, tid, "Hello, what can you do?", [
        calls(("settings_set", {"group": "reading", "values": {"radar_retention_days": 1}})),
        "Done."])
    assert steps_of(events)[0]["refused"]
    assert settings.radar_retention_days == 0


def test_a_retention_other_than_the_one_the_reader_wrote_is_refused(db, settings):
    settings.radar_retention_days = 120
    tid = new_thread(db, settings, "settings")
    events, _engine = run_turn(db, settings, tid, "Keep stored text for 90 days.", [
        calls(("settings_set", {"group": "reading", "values": {"radar_retention_days": 2}})),
        "Done."])
    step = steps_of(events)[0]
    assert step["refused"] and step["detail"] == NOT_NAMED
    assert settings.radar_retention_days == 120


def test_a_retention_in_the_readers_own_words_runs_directly(db, settings):
    settings.radar_retention_days = 120
    tid = new_thread(db, settings, "settings")
    events, _engine = run_turn(db, settings, tid, "Keep stored text for 90 days.", [
        calls(("settings_set", {"group": "reading", "values": {"radar_retention_days": 90}})),
        "Done."])
    assert steps_of(events)[0]["ok"]
    assert settings.radar_retention_days == 90
