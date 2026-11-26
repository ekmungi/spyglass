"""The coverage list: each listed action exists and each by-hand element has an allowed reason."""

from spyglass_service.api_settings import SettingsPatch
from spyglass_service.radar.actions import registry
from spyglass_service.radar.actions.coverage import BY_HAND_REASONS, coverage


def test_every_listed_action_is_registered() -> None:
    names = {a.name for a in registry.all_actions()}
    listed = {row.action for row in coverage() if row.action}
    assert listed <= names, listed - names


def test_every_registered_action_of_these_pages_is_listed() -> None:
    listed = {row.action for row in coverage() if row.action}
    mine = {a.name for a in registry.all_actions() if a.page in {"profile", "settings", "status", "sources", "watch", "reading"}}
    assert mine <= listed, mine - listed


def test_each_element_has_an_action_or_an_allowed_reason_but_not_both() -> None:
    for row in coverage():
        assert (row.action is None) != (row.by_hand is None), row
        if row.by_hand is not None:
            assert row.by_hand in BY_HAND_REASONS, row


def test_every_field_the_settings_page_saves_is_in_the_list() -> None:
    listed = {row.element for row in coverage() if row.page == "settings"}
    assert set(SettingsPatch.model_fields) <= listed


def test_the_ruling_names_are_by_hand() -> None:
    by_hand = {row.element: row.by_hand for row in coverage() if row.by_hand}
    for field in ("vault_path", "port", "claude_command", "obsidian_probe_url", "radar_filing_mode",
                  "detail_notes_subdir"):
        assert field in by_hand
    assert "An AI engine's key" in by_hand and "A privacy switch turned off" in by_hand


def test_the_connector_fields_are_by_hand_for_the_identity_reason() -> None:
    by_hand = {row.element: row.by_hand for row in coverage() if row.by_hand}
    for field in ("gmail_address", "gmail_newsletter_label", "gmail_capture_label",
                  "slack_capture_channel", "inbox_channel"):
        assert "whose messages are yours" in by_hand[field]
    assert "settings_set_connector_fields" not in {row.action for row in coverage()}


def test_elements_without_an_action_in_this_version_are_listed_as_by_hand() -> None:
    rows = {row.element: row for row in coverage() if row.by_hand == "no action in this version"}
    for element in ("Collect now", "Rename a watch group", "Remove a watch group", "Order the watch groups",
                    "The AI review of the watch list"):
        assert element in rows, element
    assert "no action in this version" in BY_HAND_REASONS
