"""The Settings actions: one checked field group at a time, never a secret, never a thing done by hand."""

import json

import pytest
from sqlmodel import Session, select

from spyglass_service.api_settings import SettingsPatch
from spyglass_service.radar.actions import registry, settings_actions
from spyglass_service.radar.actions.registry import ActionContext, run_action
from spyglass_service.radar.models import ActionLog

from ..profile_support import with_secrets
from ..test_assist_support import make_settings

SECRET_SENTENCE = "Type the key into its field in Settings; the assistant never handles keys."


@pytest.fixture
def ctx(engine, tmp_path) -> ActionContext:
    """A context with settings kept in a temporary folder."""
    return ActionContext(engine, make_settings(tmp_path), None)


@pytest.fixture
def keyed(engine, tmp_path) -> ActionContext:
    """A context whose OpenRouter engine is configured (a key is present)."""
    settings = with_secrets(make_settings(tmp_path), openrouter_api_key="sk-or-test")
    return ActionContext(engine, settings, None)


def _set(ctx: ActionContext, group: str, **values):
    """Run settings_set for one group."""
    return run_action(ctx, "settings_set", {"group": group, "values": values}, actor="test")


def _overlay(ctx: ActionContext) -> dict:
    """What is stored in the settings overlay file."""
    path = ctx.settings.overlay_path
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _log(ctx: ActionContext) -> list[ActionLog]:
    """Every row of the record of writes."""
    with Session(ctx.engine) as session:
        return list(session.exec(select(ActionLog).order_by(ActionLog.id)).all())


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
    assert all("sk-live-12345" not in row.inputs and field not in row.inputs for row in _log(ctx))


@pytest.mark.parametrize("field", [
    "vault_path", "feed_note_path", "interest_note_path", "preferences_note_path", "port",
    "yt_transcribe_cmd", "claude_command", "obsidian_mcp_server", "obsidian_probe_url",
    "detail_notes_subdir", "job_model_prepare", "job_model_file", "job_timeout_minutes",
    "radar_filing_mode", "radar_filing_quiet_minutes", "radar_filing_daily_time", "radar_filing_model",
    "radar_fda_enabled", "radar_fda_product_codes", "radar_fda_keywords",
    "gmail_address", "gmail_newsletter_label", "gmail_capture_label", "slack_capture_channel",
    "inbox_channel",
])
def test_a_field_done_by_hand_is_refused_with_a_sentence(ctx, field) -> None:
    result = run_action(ctx, "settings_set", {"group": "brief", "values": {field: "x"}}, actor="test")
    assert result.refused and "by hand in Settings" in result.error
    assert _overlay(ctx) == {}


def test_there_is_no_action_for_the_connector_fields() -> None:
    names = {a.name for a in registry.all_actions()}
    assert "settings_set_connector_fields" not in names
    assert not hasattr(settings_actions, "CONNECTOR_FIELDS")
    assert {"gmail_address", "slack_capture_channel", "inbox_channel"} <= set(settings_actions.BY_HAND)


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


def test_a_long_value_is_a_plain_error_and_stores_nothing(ctx) -> None:
    for field, group in (("chat_model", "assistant"), ("assist_default_model", "assistant"),
                         ("radar_triage_model", "judging")):
        result = _set(ctx, group, **{field: "a" * 201})
        assert not result.ok and not result.refused and "200" in result.error and field in result.error
    assert _overlay(ctx) == {} and ctx.settings.chat_model != "a" * 201
    assert _set(ctx, "assistant", chat_model="a" * 200).ok


def test_the_assistant_group_takes_its_fields(ctx) -> None:
    assert _set(ctx, "assistant", assist_default_model="llama3", chat_model="some/model").ok
    assert ctx.settings.assist_default_model == "llama3"


@pytest.mark.parametrize("group,values", [
    ("judging", {"radar_llm_provider": "openrouter"}),
    ("judging", {"radar_llm_fallback": "openrouter"}),
    ("assistant", {"assist_default_engine": "openrouter"})])
def test_which_engine_gets_the_readers_data_is_chosen_by_hand(keyed, group, values) -> None:
    result = _set(keyed, group, **values)
    assert not result.ok and result.refused and result.error == settings_actions.BY_HAND_SENTENCE
    assert _overlay(keyed) == {}
    field = next(iter(values))
    assert settings_actions.BY_HAND[field] == settings_actions.REASON_DESTINATION


def test_a_model_of_the_engine_in_use_may_still_be_chosen(keyed, monkeypatch) -> None:
    monkeypatch.setattr(settings_actions, "_engine_models", lambda ctx: {"some/model"})
    monkeypatch.setattr(settings_actions, "listed_models", lambda ctx, engine_id: {"some/model"})
    assert _set(keyed, "judging", radar_triage_model="some/model").ok
    assert _set(keyed, "assistant", assist_default_model="some/model").ok
    other = _set(keyed, "assistant", assist_default_model="other/model")
    assert other.refused and other.error == settings_actions.MODEL_SENTENCE


@pytest.mark.parametrize("value", ["openai/gpt-4o:online", "a/b/c", "model name", "x:y"])
def test_a_model_name_must_be_plain(keyed, value) -> None:
    result = _set(keyed, "judging", relevance_model=value)
    assert result.refused and result.error == settings_actions.MODEL_SENTENCE


def test_nothing_is_stored_when_one_value_of_the_request_is_not_configured(ctx) -> None:
    result = _set(ctx, "judging", radar_llm_provider="gemini", radar_triage_model="some/model")
    assert not result.ok and "Settings" in result.error
    assert _overlay(ctx) == {} and ctx.settings.radar_triage_model != "some/model"


def test_the_record_keeps_only_field_names_on_the_allow_list(ctx) -> None:
    result = run_action(ctx, "settings_set", {"group": "brief", "values": {
        "radar_brief_time": "07:30", "evil field one": 1, "openrouter_api_key": "sk-live-9",
        "x" * 300: 2}}, actor="test")
    assert not result.ok
    assert len(result.error) < 300 and "evil field" not in result.error
    row = _log(ctx)[0]
    stored = json.loads(row.inputs)
    assert stored["group"] == "brief"
    assert stored["values"] == {"radar_brief_time": "07:30", "unknown": "3 unknown fields"}
    assert "evil" not in row.inputs and "sk-live" not in row.inputs and "evil" not in row.outcome


def test_an_unknown_group_is_a_plain_error(ctx) -> None:
    result = _set(ctx, "everything", radar_brief_time="07:30")
    assert not result.ok and "group" in result.error


def test_read_gives_the_settable_values_and_never_a_by_hand_or_secret_field(ctx) -> None:
    result = run_action(ctx, "settings_read", {}, actor="test")
    assert result.ok
    values = result.result["values"]
    assert values["radar_brief_time"] == ctx.settings.radar_brief_time
    for field in ("vault_path", "port", "claude_command", "radar_filing_mode", "openrouter_api_key",
                  "gmail_address", "slack_capture_channel"):
        assert field not in values
    one = run_action(ctx, "settings_read", {"group": "privacy"}, actor="test")
    assert set(one.result["values"]) == set(settings_actions.GROUPS["privacy"])
    assert _log(ctx) == []


def test_the_plugin_state_reports_the_optional_parts(ctx) -> None:
    result = run_action(ctx, "settings_plugin_state", {}, actor="test")
    assert result.ok and {"pdf_reading", "local_ai", "missing"} <= set(result.result)


def test_every_group_field_is_a_field_the_settings_page_saves() -> None:
    saved = set(SettingsPatch.model_fields)
    for group, fields in settings_actions.GROUPS.items():
        assert set(fields) <= saved, group
    assert not set(settings_actions.BY_HAND) & {f for g in settings_actions.GROUPS.values() for f in g}


def test_every_field_the_settings_page_saves_is_settable_or_by_hand() -> None:
    settable = {f for g in settings_actions.GROUPS.values() for f in g}
    unplaced = set(SettingsPatch.model_fields) - settable - set(settings_actions.BY_HAND)
    assert unplaced == set()


def test_a_judging_model_its_engine_does_not_list_is_refused(keyed, monkeypatch) -> None:
    monkeypatch.setattr(settings_actions, "listed_models", lambda ctx, engine_id: {"some/model"})
    other = _set(keyed, "judging", radar_claude_triage_model="opus")
    assert other.refused and other.error == settings_actions.MODEL_SENTENCE


def test_a_judging_model_of_an_engine_without_a_list_is_set_by_hand(keyed, monkeypatch) -> None:
    monkeypatch.setattr(settings_actions, "listed_models", lambda ctx, engine_id: set())
    result = _set(keyed, "judging", radar_antigravity_model="gemini-x")
    assert result.refused and result.error == settings_actions.JUDGING_BY_HAND_SENTENCE
    assert _set(keyed, "judging", radar_antigravity_model="").ok


def test_lowering_the_retention_is_told_apart_from_raising_it(keyed) -> None:
    keyed.settings.radar_retention_days = 120
    assert settings_actions.lowers_retention(keyed.settings, {"radar_retention_days": 30})
    assert not settings_actions.lowers_retention(keyed.settings, {"radar_retention_days": 200})
    assert not settings_actions.lowers_retention(keyed.settings, {"radar_retention_days": 0})
    assert not settings_actions.lowers_retention(keyed.settings, {"radar_brief_time": "06:30"})
