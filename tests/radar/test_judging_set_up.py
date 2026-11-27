# ruff: noqa: F811
"""A local program that is only installed never judges stories: the reader has to set it up.

The judging chain and the set-up state agree on one rule. A provider counts when its key is
present, when it is a local program the reader switched on (the same switches the assistant
uses), or when the reader named it as the judging engine or as a fallback.
"""

import pytest

from spyglass_service.radar import llm_chain
from spyglass_service.radar.assist import registry
from spyglass_service.radar.setup_state import require_judging_engine, setup_state

from .profile_support import with_secrets
from .test_assist_support import clean_assist_env, empty_db as db, make_settings  # noqa: F401


@pytest.fixture
def installed(monkeypatch) -> None:
    """Pretend the Claude Code command and the Antigravity command are installed."""
    monkeypatch.setattr("spyglass_service.radar.llm_chain._find_claude", lambda s: "/bin/claude")
    monkeypatch.setattr("spyglass_service.radar.llm_chain._agy_ready", lambda s: (True, None))


def test_an_installed_command_with_no_switch_is_not_a_judging_engine(tmp_path, db, installed) -> None:
    settings = make_settings(tmp_path)
    state = setup_state(db, settings)
    assert state["judging_engine"] is False and state["assistant_engine"] is False
    assert "engine" in state["missing"] and state["ready"] is False
    assert llm_chain.provider_order(settings) == ["openrouter"]
    assert llm_chain.any_available(settings)[0] is False


def test_no_judging_call_reaches_an_installed_command_nobody_switched_on(tmp_path, installed) -> None:
    from spyglass_service.radar.llm_errors import LlmUnavailable
    from spyglass_service.radar.llm_route import routed_chat_json

    called: list[str] = []

    def spy(*_a, **_k) -> dict:
        called.append("cli")
        return {}

    def openrouter(*_a, **_k) -> dict:
        raise LlmUnavailable("No OpenRouter key is set.")

    with pytest.raises(LlmUnavailable):
        routed_chat_json(make_settings(tmp_path), "triage", [], {}, claude_call=spy, agy_call=spy,
                         openrouter_call=openrouter)
    assert called == []


def test_the_switch_in_settings_makes_an_installed_command_an_engine(tmp_path, db, installed) -> None:
    state = setup_state(db, make_settings(tmp_path, assist_claude_code_enabled=True))
    assert state["judging_engine"] is True and state["assistant_engine"] is True
    assert state["missing"] == ["introduction", "areas", "sources"]


def test_the_switch_on_the_engines_page_counts_too(tmp_path, db, installed) -> None:
    settings = make_settings(tmp_path)
    llm_chain.bind_switch_store(settings, db)
    from sqlmodel import Session

    with Session(db) as session:
        registry.configure_engine(settings, session, "claude_code", enabled=True)
    assert setup_state(db, settings)["judging_engine"] is True
    with Session(db) as session:
        registry.configure_engine(settings, session, "claude_code", enabled=False)
    assert setup_state(db, settings)["judging_engine"] is False


def test_an_explicit_choice_of_the_judging_engine_counts(tmp_path, db, installed) -> None:
    state = setup_state(db, make_settings(tmp_path, radar_llm_provider="antigravity"))
    assert state["judging_engine"] is True
    # The assistant has no switch on, so the set-up is still missing an engine.
    assert state["assistant_engine"] is False
    assert "engine" in state["missing"] and state["ready"] is False


def test_a_named_fallback_counts_but_an_unnamed_installed_command_does_not(tmp_path, installed) -> None:
    named = make_settings(tmp_path, radar_llm_fallback="claude_code")
    assert llm_chain.any_configured(named) is True
    assert llm_chain.provider_order(named) == ["claude_code"]
    assert llm_chain.any_configured(make_settings(tmp_path)) is False


def test_the_first_choice_skips_an_installed_command_that_is_not_switched_on(tmp_path, installed) -> None:
    settings = with_secrets(make_settings(tmp_path), gemini_api_key="g-test")
    assert llm_chain.provider_order(settings) == ["gemini"]
    switched = with_secrets(settings, assist_claude_code_enabled=True)
    assert llm_chain.provider_order(switched) == ["claude_code"]


def test_the_engine_is_missing_when_only_one_of_the_two_is_there(tmp_path, db, installed) -> None:
    settings = make_settings(tmp_path, radar_llm_provider="claude_code")
    state = setup_state(db, settings)
    assert state["judging_engine"] and not state["assistant_engine"]
    assert state["missing"][0] == "engine"
    with pytest.raises(Exception):
        require_judging_engine(make_settings(tmp_path))


def test_a_reader_whose_saved_settings_name_an_engine_keeps_it(tmp_path, db, installed) -> None:
    settings = make_settings(tmp_path, radar_llm_provider="claude_code",
                             assist_claude_code_enabled=True)
    state = setup_state(db, settings)
    assert state["judging_engine"] and state["assistant_engine"]
    assert llm_chain.provider_order(settings) == ["claude_code"]


def test_the_settings_page_is_told_the_judging_engine_in_use_when_none_was_chosen(tmp_path, installed) -> None:
    from spyglass_service.api_settings import _serialize

    settings = make_settings(tmp_path)
    assert _serialize(settings)["radar_llm_provider"] == "openrouter"
    switched = with_secrets(settings, assist_claude_code_enabled=True)
    assert _serialize(switched)["radar_llm_provider"] == "claude_code"


def test_the_settings_page_is_told_the_judging_engine_the_reader_chose(tmp_path, installed) -> None:
    from spyglass_service.api_settings import _serialize

    chosen = make_settings(tmp_path, radar_llm_provider="gemini", assist_claude_code_enabled=True)
    assert _serialize(chosen)["radar_llm_provider"] == "gemini"
