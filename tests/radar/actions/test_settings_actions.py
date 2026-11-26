"""The Settings actions: one checked field group at a time, never a secret, never a thing done by hand."""

import json

import pytest
from sqlmodel import Session, select

from spyglass_service.api_settings import SettingsPatch
from spyglass_service.radar.actions import settings_actions
from spyglass_service.radar.actions.registry import ActionContext, run_action
from spyglass_service.radar.models import ActionLog

from ..test_assist_support import make_settings

SECRET_SENTENCE = "Type the key into its field in Settings; the assistant never handles keys."


@pytest.fixture
def ctx(engine, tmp_path) -> ActionContext:
    """A context with settings kept in a temporary folder."""
    return ActionContext(engine, make_settings(tmp_path), None)


def _set(ctx: ActionContext, group: str, **values):
    """Run settings_set for one group."""
    return run_action(ctx, "settings_set", {"group": group, "values": values}, actor="test")


def _overlay(ctx: ActionContext) -> dict:
    """What is stored in the settings overlay file."""
    path = ctx.settings.overlay_path
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def test_a_field_of_the_group_is_saved_and_applied_at_once(ctx) -> None:
    result = _set(ctx, "brief", radar_brief_time="07:30", radar_collect_hours=3)
    assert result.ok
    assert ctx.settings.radar_brief_time == "07:30" and ctx.settings.radar_collect_hours == 3
    assert _overlay(ctx)["radar_brief_time"] == "07:30"
    assert result.result["changed"] == {"radar_brief_time": "07:30", "radar_collect_hours": 3}


def test_a_value_that_fails_its_check_changes_nothing(ctx) -> None:
    before = ctx.settings.radar_brief_time
    result = _set(ctx, "brief", radar_brief_time="25:99", radar_collect_hours=3)
    assert not result.ok and "radar_brief_time" in result.error
    assert ctx.settings.radar_brief_time == before and ctx.settings.radar_collect_hours != 3
    assert _overlay(ctx) == {}


def test_a_field_of_another_group_is_a_plain_error(ctx) -> None:
    result = _set(ctx, "privacy", radar_brief_time="07:30")
    assert not result.ok and not result.refused
    assert "radar_brief_time" in result.error and "privacy_proxy_images" in result.error
    assert _overlay(ctx) == {}


def test_nothing_to_change_is_an_error(ctx) -> None:
    assert not _set(ctx, "brief").ok


@pytest.mark.parametrize("field", ["openrouter_api_key", "slack_bot_token", "gmail_app_password",
                                   "raindrop_token", "jina_api_key", "anything_secret"])
def test_a_secret_field_is_answered_with_the_sentence_and_the_key_is_not_kept(ctx, field) -> None:
    result = run_action(ctx, "settings_set", {"group": "judging", "values": {field: "sk-live-12345"}},
                        actor="test")
    assert result.refused and result.error == SECRET_SENTENCE
    assert _overlay(ctx) == {}
    with Session(ctx.engine) as session:
        rows = session.exec(select(ActionLog)).all()
    assert all("sk-live-12345" not in row.inputs for row in rows)


@pytest.mark.parametrize("field", [
    "vault_path", "feed_note_path", "interest_note_path", "preferences_note_path", "port",
    "yt_transcribe_cmd", "claude_command", "obsidian_mcp_server", "obsidian_probe_url",
    "detail_notes_subdir", "job_model_prepare", "job_model_file", "job_timeout_minutes",
    "radar_filing_mode", "radar_filing_quiet_minutes", "radar_filing_daily_time", "radar_filing_model",
    "radar_fda_enabled", "radar_fda_product_codes", "radar_fda_keywords",
])
def test_a_field_done_by_hand_is_refused_with_a_sentence(ctx, field) -> None:
    result = run_action(ctx, "settings_set", {"group": "brief", "values": {field: "x"}}, actor="test")
    assert result.refused and "by hand in Settings" in result.error
    assert _overlay(ctx) == {}


def test_a_privacy_protection_may_be_switched_on_but_not_off(ctx) -> None:
    assert _set(ctx, "privacy", privacy_proxy_images=True).ok
    off = _set(ctx, "privacy", privacy_proxy_images=False)
    assert off.refused and "by hand in Settings" in off.error and "privacy" in off.error.lower()
    assert ctx.settings.privacy_proxy_images is True
    assert _set(ctx, "privacy", privacy_send_examples=False, jina_enabled=False,
                privacy_allow_bot_checks=False).ok
    on = _set(ctx, "privacy", jina_enabled=True)
    assert on.refused and ctx.settings.jina_enabled is False


def test_one_refused_switch_stops_the_whole_request(ctx) -> None:
    result = _set(ctx, "privacy", privacy_send_examples=False, privacy_proxy_images=False)
    assert result.refused
    assert ctx.settings.privacy_send_examples is True and _overlay(ctx) == {}


def test_the_assistant_and_judging_groups_take_their_fields(ctx) -> None:
    assert _set(ctx, "assistant", assist_default_engine="ollama", assist_default_model="llama3").ok
    assert ctx.settings.assist_default_engine == "ollama"
    assert _set(ctx, "judging", radar_llm_provider="gemini").ok
    assert not _set(ctx, "judging", radar_llm_provider="nonsense").ok


def test_an_unknown_group_is_a_plain_error(ctx) -> None:
    result = _set(ctx, "everything", radar_brief_time="07:30")
    assert not result.ok and "group" in result.error


def test_read_gives_the_settable_values_and_never_a_by_hand_or_secret_field(ctx) -> None:
    result = run_action(ctx, "settings_read", {}, actor="test")
    assert result.ok
    values = result.result["values"]
    assert values["radar_brief_time"] == ctx.settings.radar_brief_time
    for field in ("vault_path", "port", "claude_command", "radar_filing_mode", "openrouter_api_key"):
        assert field not in values
    one = run_action(ctx, "settings_read", {"group": "privacy"}, actor="test")
    assert set(one.result["values"]) == set(settings_actions.GROUPS["privacy"])
    with Session(ctx.engine) as session:
        assert session.exec(select(ActionLog)).all() == []


def test_the_connector_fields_are_set_but_not_their_secrets(ctx) -> None:
    result = run_action(ctx, "settings_set_connector_fields",
                        {"values": {"gmail_address": "me@example.test", "slack_capture_channel": "links"}},
                        actor="test")
    assert result.ok and ctx.settings.gmail_address == "me@example.test"
    secret = run_action(ctx, "settings_set_connector_fields",
                        {"values": {"gmail_app_password": "abcd efgh"}}, actor="test")
    assert secret.refused and secret.error == SECRET_SENTENCE
    other = run_action(ctx, "settings_set_connector_fields", {"values": {"radar_brief_time": "07:30"}},
                       actor="test")
    assert not other.ok
    assert "gmail_app_password" not in _overlay(ctx)


def test_the_plugin_state_reports_the_optional_parts(ctx) -> None:
    result = run_action(ctx, "settings_plugin_state", {}, actor="test")
    assert result.ok and {"pdf_reading", "local_ai", "missing"} <= set(result.result)


def test_every_group_field_is_a_field_the_settings_page_saves() -> None:
    saved = set(SettingsPatch.model_fields)
    for group, fields in settings_actions.GROUPS.items():
        assert set(fields) <= saved, group
    assert set(settings_actions.CONNECTOR_FIELDS) <= saved
    assert not set(settings_actions.BY_HAND) & {f for g in settings_actions.GROUPS.values() for f in g}


def test_every_field_the_settings_page_saves_is_settable_or_by_hand() -> None:
    settable = {f for g in settings_actions.GROUPS.values() for f in g} | set(settings_actions.CONNECTOR_FIELDS)
    unplaced = set(SettingsPatch.model_fields) - settable - set(settings_actions.BY_HAND)
    assert unplaced == set()
