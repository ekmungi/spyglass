"""The record of writes cuts long nested keys, and never lets a cut hide a secret word."""

import json

from spyglass_service.radar.actions.log import inputs_text


def test_a_long_key_of_a_nested_dict_is_cut_to_forty_characters() -> None:
    stored = json.loads(inputs_text("x.action", {"values": {"k" * 500: "kept"}}))
    assert list(stored["values"]) == ["k" * 40]
    assert stored["values"]["k" * 40] == "kept"


def test_a_secret_word_after_the_cut_point_still_removes_the_value() -> None:
    sneaky = "a" * 1100 + "_token"
    stored = json.loads(inputs_text("x.action", {"values": {sneaky: "sk-secret", "ok": "fine"}}))
    assert stored == {"values": {"ok": "fine"}}
    assert "sk-secret" not in inputs_text("x.action", {"values": {sneaky: "sk-secret"}})


def test_short_keys_are_stored_unchanged() -> None:
    stored = json.loads(inputs_text("x.action", {"group": "privacy", "values": {"a": 1}}))
    assert stored == {"group": "privacy", "values": {"a": 1}}
