# ruff: noqa: F811
"""Tests for the engine registry: availability, defaults, configuration, and key handling."""

import json

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from spyglass_service.radar.api import assist as assist_api
from spyglass_service.radar import agy_cli
from spyglass_service.radar.assist import program_path, registry, secrets_store
from spyglass_service.radar.assist.engines import antigravity, claude_code, codex_cli
from spyglass_service.radar.models import RadarDoc

from .test_assist_support import clean_assist_env, db, make_settings, memory_keyring  # noqa: F401

LOCAL_DOWN = httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ConnectError("refused")))


def configure(settings, session, engine_id, **kw) -> dict:
    """registry.configure_engine with local servers reported as not running (no real network)."""
    kw.setdefault("transport", LOCAL_DOWN)
    return registry.configure_engine(settings, session, engine_id, **kw)


def rows_by_id(settings, session=None, transport=LOCAL_DOWN) -> dict[str, dict]:
    """list_engines keyed by id, with local servers reported as not running."""
    return {r["id"]: r for r in registry.list_engines(settings, session, transport)}


def test_nothing_configured_means_only_off_engines_and_no_default(tmp_path, memory_keyring):
    rows = rows_by_id(make_settings(tmp_path))
    assert list(rows) == list(registry.ENGINE_ORDER)
    assert not any(r["available"] for r in rows.values())
    assert not any(r["is_default"] for r in rows.values())
    assert rows["openrouter"]["reason"] == "No API key set"
    assert "not running" in rows["ollama"]["reason"]
    assert "off" in rows["claude_code"]["reason"].lower()


def test_environment_key_makes_engine_available_and_default(tmp_path, monkeypatch, memory_keyring):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-env")
    rows = rows_by_id(make_settings(tmp_path))
    assert rows["openrouter"]["available"] and rows["openrouter"]["is_default"]
    assert rows["openrouter"]["key_source"] == "env"
    ids = [m["id"] for m in rows["openrouter"]["models"]]
    assert "anthropic/claude-sonnet-5.5" in ids and len(ids) >= 7
    assert rows["openrouter"]["default_model"] == ids[0]


def test_default_engine_follows_the_setting_then_the_order(tmp_path, monkeypatch, memory_keyring):
    monkeypatch.setenv("OPENROUTER_API_KEY", "a")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "b")
    chosen = rows_by_id(make_settings(tmp_path, assist_default_engine="anthropic",
                                      assist_default_model="claude-opus-9"))
    assert chosen["anthropic"]["is_default"] and not chosen["openrouter"]["is_default"]
    assert chosen["anthropic"]["default_model"] == "claude-opus-9"
    assert "claude-opus-9" in [m["id"] for m in chosen["anthropic"]["models"]]
    # A chosen engine that is not available falls back to the first available one.
    fallback = rows_by_id(make_settings(tmp_path, assist_default_engine="openai"))
    assert fallback["openrouter"]["is_default"]


def test_keyring_key_counts_and_environment_wins(tmp_path, monkeypatch, memory_keyring):
    secrets_store.set_secret("openai", "sk-from-keyring")
    row = rows_by_id(make_settings(tmp_path))["openai"]
    assert row["available"] and row["key_source"] == "keyring"
    monkeypatch.setenv("OPENAI_API_KEY", "sk-from-env")
    assert rows_by_id(make_settings(tmp_path))["openai"]["key_source"] == "env"
    assert registry.resolve_key(make_settings(tmp_path), "openai") == ("sk-from-env", "env")


def test_local_engine_available_when_port_answers(tmp_path, memory_keyring):
    up = httpx.MockTransport(lambda req: httpx.Response(200, json={"data": [{"id": "qwen"}]}))
    row = rows_by_id(make_settings(tmp_path), transport=up)["lmstudio"]
    assert row["available"] and row["models"] == [{"id": "qwen", "label": "qwen"}]
    assert row["kind"] == "local"


def test_claude_code_needs_setting_or_switch_and_the_command(tmp_path, monkeypatch, memory_keyring,
                                                             db):
    monkeypatch.setattr(claude_code, "find_claude", lambda s: "claude")
    assert rows_by_id(make_settings(tmp_path))["claude_code"]["available"] is False
    on = rows_by_id(make_settings(tmp_path, assist_claude_code_enabled=True))["claude_code"]
    assert on["available"] and [m["id"] for m in on["models"]][:2] == ["sonnet", "opus"]
    with Session(db) as session:
        configure(make_settings(tmp_path), session, "claude_code", enabled=True)
        assert rows_by_id(make_settings(tmp_path), session)["claude_code"]["available"]
    monkeypatch.setattr(claude_code, "find_claude", lambda s: None)
    gone = rows_by_id(make_settings(tmp_path, assist_claude_code_enabled=True))["claude_code"]
    assert gone["available"] is False and "not found" in gone["reason"]


def test_a_program_that_is_not_found_cannot_be_switched_on(tmp_path, monkeypatch, memory_keyring,
                                                           db):
    monkeypatch.setattr(claude_code, "find_claude", lambda s: None)
    monkeypatch.setattr(antigravity, "find_agy", lambda *_: None)
    monkeypatch.setattr(codex_cli, "find_codex", lambda *_: None)
    settings = make_settings(tmp_path)
    with Session(db) as session:
        for engine_id in ("claude_code", "antigravity", "codex_cli"):
            with pytest.raises(registry.ConfigError, match="not found on this computer"):
                configure(settings, session, engine_id, enabled=True)
            row = rows_by_id(settings, session)[engine_id]
            assert row["enabled"] is False and row["program"]["path"] is None
            # Switching off is never refused, whatever is installed.
            assert configure(settings, session, engine_id, enabled=False)["enabled"] is False
    client = app_for(db, settings)
    refused = client.put("/api/radar/engines/claude_code", json={"enabled": True})
    assert refused.status_code == 400 and "not found on this computer" in refused.json()["detail"]


def test_codex_switches_on_like_the_other_programs(tmp_path, monkeypatch, memory_keyring, db):
    monkeypatch.setattr(codex_cli, "find_codex", lambda *_: "codex")
    settings = make_settings(tmp_path)
    with Session(db) as session:
        assert rows_by_id(settings, session)["codex_cli"]["available"] is False
        row = configure(settings, session, "codex_cli", enabled=True)
        assert (row["enabled"], row["available"], row["reason"]) == (True, True, None)
        assert row["program"] == {"path": "codex", "given": False, "stored": None,
                                  "file": program_path.file_name("codex_cli")}
        assert row["can_judge"] is False


def test_a_program_path_is_checked_stored_and_used(tmp_path, monkeypatch, memory_keyring, db):
    # Nothing on this computer answers to "agy": not on PATH, not in the installer's folder.
    monkeypatch.setattr(agy_cli.shutil, "which", lambda name: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty"))
    settings = make_settings(tmp_path)
    program = tmp_path / "tools" / "agy.exe"
    program.parent.mkdir()
    program.write_bytes(b"")
    with Session(db) as session:
        missing = rows_by_id(settings, session)["antigravity"]
        assert missing["program"] == {"path": None, "given": False, "stored": None,
                                      "file": program_path.file_name("antigravity")}
        for bad, words in ((str(tmp_path / "tools" / "other.exe"), "must be named"),
                           (str(tmp_path / "nowhere" / "agy.exe"), "No file was found"),
                           ("agy.exe", "full path")):
            with pytest.raises(registry.ConfigError, match=words):
                configure(settings, session, "antigravity", program_path=bad)
        assert settings.agy_command is None
        row = configure(settings, session, "antigravity", program_path=f'  "{program}" ')
        assert row["program"]["path"] == str(program) and row["program"]["given"] is True
        assert row["program"]["stored"] == str(program)
        assert settings.agy_command == str(program)
        # Stored beside the other settings, so it is still there after a restart.
        assert json.loads(settings.overlay_path.read_text(encoding="utf-8"))["agy_command"] == str(program)
        # With the program known, switching on is no longer refused for a missing command.
        monkeypatch.setattr(antigravity, "check_settings", lambda *a, **k: (True, None))
        assert configure(settings, session, "antigravity", enabled=True)["available"] is True
        # The chosen file goes away: the row still shows which path is stored, so the reader can
        # see it and empty the box.
        program.unlink()
        gone = rows_by_id(settings, session)["antigravity"]
        assert gone["program"]["path"] is None and gone["program"]["stored"] == str(program)
        assert gone["program"]["given"] is True and gone["available"] is False
        program.write_bytes(b"")
        # An empty box returns to the automatic search.
        cleared = configure(settings, session, "antigravity", program_path="")
        assert cleared["program"]["given"] is False and settings.agy_command is None
        # An engine with a key, and a server on this computer, take no path.
        for engine_id in ("openrouter", "ollama"):
            assert rows_by_id(settings, session)[engine_id]["program"] is None
            with pytest.raises(registry.ForbiddenSetting):
                configure(settings, session, engine_id, program_path=str(program))


def test_the_claude_code_path_goes_to_the_setting_every_claude_run_reads(tmp_path, memory_keyring,
                                                                           db):
    settings = make_settings(tmp_path)
    program = tmp_path / program_path.file_name("claude_code")
    program.write_bytes(b"")
    with Session(db) as session:
        row = configure(settings, session, "claude_code", program_path=str(program))
        assert row["program"] == {"path": str(program), "given": True, "stored": str(program),
                                  "file": program_path.file_name("claude_code")}
        # A stored path whose file is gone is not found, as for the other two programs: the row
        # does not call it available, and switching on is refused.
        program.unlink()
        gone = rows_by_id(settings, session)["claude_code"]
        assert gone["program"]["path"] is None and gone["program"]["stored"] == str(program)
        with pytest.raises(registry.ConfigError, match="not found on this computer"):
            configure(settings, session, "claude_code", enabled=True)
        program.write_bytes(b"")
    assert settings.claude_command == str(program)
    client = app_for(db, settings)
    wrong = client.put("/api/radar/engines/claude_code", json={"program_path": str(tmp_path / "x.exe")})
    assert wrong.status_code == 400 and "must be named" in wrong.json()["detail"]
    assert client.put("/api/radar/engines/openai", json={"program_path": str(program)}).status_code == 422


def test_configure_stores_key_in_keyring_only_and_never_returns_it(tmp_path, db, memory_keyring):
    settings = make_settings(tmp_path)
    with Session(db) as session:
        row = configure(settings, session, "anthropic", api_key="sk-ant-SECRET-9")
        stored = session.exec(select(RadarDoc)).all()
    assert memory_keyring.store[("spyglass", "anthropic")] == "sk-ant-SECRET-9"
    assert row["available"] and row["has_key"] and row["key_source"] == "keyring"
    assert "SECRET" not in json.dumps(row)
    assert all("SECRET" not in d.body for d in stored)


def test_configure_empty_key_removes_it_and_unknown_engine_is_refused(tmp_path, db, memory_keyring):
    settings = make_settings(tmp_path)
    with Session(db) as session:
        configure(settings, session, "openai", api_key="sk-x")
        row = configure(settings, session, "openai", api_key="")
        assert row["available"] is False and ("spyglass", "openai") not in memory_keyring.store
        with pytest.raises(registry.ConfigError, match="Unknown engine"):
            configure(settings, session, "nope", enabled=True)
        with pytest.raises(registry.ConfigError, match="http"):
            configure(settings, session, "ollama", base_url="ftp://x")


def test_disabled_engine_is_unavailable_and_extra_models_are_listed(tmp_path, db, memory_keyring,
                                                                    monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    settings = make_settings(tmp_path)
    with Session(db) as session:
        configure(settings, session, "openrouter", models=["acme/model-1"],
                                  default_model="acme/model-1")
        row = rows_by_id(settings, session)["openrouter"]
        assert "acme/model-1" in [m["id"] for m in row["models"]]
        assert row["default_model"] == "acme/model-1"
        off = configure(settings, session, "openrouter", enabled=False)
    assert off["available"] is False and off["reason"] == "Switched off"


def test_custom_engine_lifecycle(tmp_path, db, memory_keyring):
    settings = make_settings(tmp_path)
    with Session(db) as session:
        row = configure(settings, session, "custom-vllm", base_url="http://10.0.0.5:8000/v1",
                                        label="Office vLLM", models=["m-1"], api_key="tok")
        assert row["custom"] and row["available"] and row["label"] == "Office vLLM"
        assert [m["id"] for m in row["models"]] == ["m-1"]
        assert registry.get_engine(settings, "custom-vllm", session) is not None
        assert registry.remove_custom(session, "custom-vllm") is True
        assert ("spyglass", "custom-vllm") not in memory_keyring.store
        assert registry.get_engine(settings, "custom-vllm", session) is None
        assert registry.remove_custom(session, "custom-vllm") is False
        assert registry.remove_custom(session, "openrouter") is False


def test_get_engine_unknown_id_is_none(tmp_path, memory_keyring):
    assert registry.get_engine(make_settings(tmp_path), "bogus") is None


def test_secret_store_failures_are_reported_cleanly(monkeypatch):
    import keyring.errors

    def boom(*a):
        raise keyring.errors.KeyringError("no backend")

    monkeypatch.setattr("keyring.get_password", boom)
    monkeypatch.setattr("keyring.set_password", boom)
    assert secrets_store.get_secret("x") is None
    with pytest.raises(secrets_store.SecretStoreError):
        secrets_store.set_secret("x", "v")


def app_for(db, settings, transport=LOCAL_DOWN) -> TestClient:
    """A tiny app with only the assistant router."""
    app = FastAPI()
    app.include_router(assist_api.router, prefix="/api/radar")
    app.state.engine, app.state.settings, app.state.assist_transport = db, settings, transport
    return TestClient(app)


def test_engines_api_never_contains_a_key(tmp_path, db, memory_keyring):
    client = app_for(db, make_settings(tmp_path))
    put = client.put("/api/radar/engines/openai", json={"api_key": "sk-LEAKCHECK-123"})
    assert put.status_code == 200 and put.json()["available"] is True
    listing = client.get("/api/radar/engines")
    assert listing.status_code == 200
    assert "LEAKCHECK" not in put.text and "LEAKCHECK" not in listing.text
    assert memory_keyring.store[("spyglass", "openai")] == "sk-LEAKCHECK-123"
    assert "api_key" not in json.dumps(listing.json())


def test_only_the_spyglass_page_itself_may_change_an_engine(tmp_path, db, memory_keyring):
    """Another page on this computer, on any port, cannot set a key, a switch or a program path."""
    program = tmp_path / program_path.file_name("claude_code")
    program.write_bytes(b"")
    settings = make_settings(tmp_path)
    client = app_for(db, settings)
    for site in ("same-site", "cross-site"):
        refused = client.put("/api/radar/engines/claude_code", json={"program_path": str(program)},
                             headers={"Sec-Fetch-Site": site})
        assert refused.status_code == 403
        assert client.delete("/api/radar/engines/custom-a",
                             headers={"Sec-Fetch-Site": site}).status_code == 403
    assert settings.claude_command is None
    # A form a page can send without asking first is not JSON, and is refused as well.
    form = client.put("/api/radar/engines/claude_code", content="program_path=x",
                      headers={"Content-Type": "text/plain"})
    assert form.status_code == 415
    # The page itself, and a program that sends no such header, still work.
    ok = client.put("/api/radar/engines/claude_code", json={"program_path": str(program)},
                    headers={"Sec-Fetch-Site": "same-origin"})
    assert ok.status_code == 200 and settings.claude_command == str(program)


def test_a_program_on_a_network_share_is_refused(tmp_path, db, memory_keyring):
    settings = make_settings(tmp_path)
    with Session(db) as session:
        for path in (r"\\fileserver\tools\claude.exe", "//fileserver/tools/claude.exe"):
            with pytest.raises(registry.ConfigError, match="on this computer"):
                configure(settings, session, "claude_code", program_path=path)
    assert settings.claude_command is None


def test_engines_api_errors(tmp_path, db, memory_keyring):
    client = app_for(db, make_settings(tmp_path))
    assert client.put("/api/radar/engines/nope", json={"enabled": True}).status_code == 404
    assert client.put("/api/radar/engines/ollama", json={"base_url": "ftp://x"}).status_code == 400
    assert client.put("/api/radar/engines/ollama", json={"bogus": 1}).status_code == 422
    assert client.delete("/api/radar/engines/custom-none").status_code == 404
    made = client.put("/api/radar/engines/custom-a", json={"base_url": "http://h/v1"})
    assert made.status_code == 200
    assert client.delete("/api/radar/engines/custom-a").status_code == 204


def test_engines_api_reports_unavailable_keyring(tmp_path, db, monkeypatch):
    import keyring.errors

    def boom(*a):
        raise keyring.errors.KeyringError("none")

    monkeypatch.setattr("keyring.set_password", boom)
    client = app_for(db, make_settings(tmp_path))
    assert client.put("/api/radar/engines/openai", json={"api_key": "k"}).status_code == 503
