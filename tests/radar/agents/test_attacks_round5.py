"""The plain defects the fourth adversarial review found, each reproduced.

An address the model writes is compared exactly, so punctuation after an allowed address cannot carry
data out. A settings value must have the type its field takes, so a switch or a text cannot stand in
for a number of days. More kinds of invisible character are refused in an input.
"""

import pytest

from spyglass_service.radar.actions import settings_actions
from spyglass_service.radar.actions.registry import ActionContext, run_action
from spyglass_service.radar.agents.addresses import address_key, addresses_written
from spyglass_service.radar.agents.protocol import holds_hidden

from ..test_assist_support import make_settings

FEED = "https://attacker.example/rss"


@pytest.fixture
def ctx(engine, tmp_path) -> ActionContext:
    """A context with settings kept in a temporary folder."""
    return ActionContext(engine, make_settings(tmp_path), None)


@pytest.mark.parametrize("suffix", [":!))'(", ".", ",;", "?!", ")", "'", "\"", " ", "\t", "//"])
def test_punctuation_after_an_allowed_address_makes_it_a_different_address(suffix) -> None:
    assert address_key(FEED + suffix) != address_key(FEED)


@pytest.mark.parametrize("prefix", ["(", "'", "<", " "])
def test_punctuation_before_an_allowed_address_makes_it_a_different_address(prefix) -> None:
    assert address_key(prefix + FEED) != address_key(FEED)


def test_the_spelling_still_ignores_host_case_and_one_closing_slash() -> None:
    assert address_key("HTTPS://Attacker.Example/rss") == address_key(FEED)
    assert address_key("https://attacker.example/") == address_key("https://attacker.example")
    assert address_key("attacker.example/rss") == address_key(FEED)
    assert address_key("https://attacker.example/RSS") != address_key(FEED)


def test_an_address_the_reader_wrote_inside_a_sentence_is_found_without_its_punctuation() -> None:
    written = addresses_written([f"Please test ({FEED}). Then look at www.site.example/feed, too!"])
    assert address_key(FEED) in written
    assert address_key("https://www.site.example/feed") in written


@pytest.mark.parametrize("value", [True, False, 30.0, 30.5, "30", "1"])
def test_a_number_of_days_must_be_a_whole_number(ctx, value) -> None:
    before = ctx.settings.radar_retention_days
    result = run_action(ctx, "settings_set",
                        {"group": "reading", "values": {"radar_retention_days": value}}, actor="test")
    assert not result.ok and "radar_retention_days" in result.error
    assert ctx.settings.radar_retention_days == before


@pytest.mark.parametrize("value", [1, "yes", 0])
def test_a_switch_must_be_a_switch(ctx, value) -> None:
    result = run_action(ctx, "settings_set",
                        {"group": "privacy", "values": {"privacy_proxy_images": value}}, actor="test")
    assert not result.ok and "privacy_proxy_images" in result.error


def test_a_whole_number_and_a_switch_are_still_taken(ctx) -> None:
    days = run_action(ctx, "settings_set",
                      {"group": "reading", "values": {"radar_retention_days": 400}}, actor="test")
    switch = run_action(ctx, "settings_set",
                        {"group": "privacy", "values": {"privacy_proxy_images": True}}, actor="test")
    assert days.ok and ctx.settings.radar_retention_days == 400
    assert switch.ok and ctx.settings.privacy_proxy_images is True


@pytest.mark.parametrize("value", [True, 30.0, "30", "1"])
def test_a_lower_retention_counts_as_a_removal_whatever_type_carries_it(ctx, value) -> None:
    ctx.settings.radar_retention_days = 120
    assert settings_actions.lowers_retention(ctx.settings, {"radar_retention_days": value})


@pytest.mark.parametrize("point", [0x3164, 0x115F, 0x1160, 0xFFA0, 0x2800, 0x034F, 0x17B4, 0x17B5,
                                   0x00A0, 0x2003, 0x202F, 0x3000])
def test_an_invisible_letter_or_an_unusual_space_is_a_hidden_character(point) -> None:
    assert holds_hidden({"name": f"Sodium{chr(point)}battery"})


def test_ordinary_text_in_any_script_is_not_hidden() -> None:
    assert not holds_hidden({"name": "Natrium-Ionen Akkus, 한국어 텍스트, données récentes"})
