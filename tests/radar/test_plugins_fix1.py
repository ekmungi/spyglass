# ruff: noqa: F811
"""Connector secrets, second round: every fresh settings object, an unreadable key store, plain keys,
a Test call that leaves nothing behind, and removing a saved key."""

import json
import logging
import threading
from types import SimpleNamespace

import httpx
import keyring
import pytest
from fastapi.testclient import TestClient

from spyglass_service import openrouter
from spyglass_service.app import create_app
from spyglass_service.config import Settings, apply_overlay
from spyglass_service.radar import plugin_check
from spyglass_service.radar.connector_secrets import connector_secret, sync_connector_secrets

from .test_plugins import (  # noqa: F401  (fixtures and helpers shared with the first round)
    APP, BOT, DROP, _no_secrets_in_the_environment, field, json_reply, rig, store_slack, web,
)

KEY = ("spyglass", "connector:slack_bot_token")


# ---- 1. every fresh settings object sees the key store -----------------------------------------


def test_the_overlay_function_fills_in_key_store_secrets(tmp_path) -> None:
    keyring.set_password(*KEY, BOT)
    settings = apply_overlay(Settings(_env_file=None, data_dir=tmp_path))
    assert settings.slack_bot_token == BOT
    assert connector_secret(settings, "slack_bot_token") == (BOT, "keyring")


def test_the_overlay_function_fills_in_secrets_when_an_overlay_file_exists(tmp_path) -> None:
    (tmp_path / "settings.json").write_text(json.dumps({"inbox_channel": "x"}), encoding="utf-8")
    keyring.set_password(*KEY, BOT)
    settings = apply_overlay(Settings(_env_file=None, data_dir=tmp_path))
    assert settings.inbox_channel == "x" and settings.slack_bot_token == BOT


def test_the_backstop_scrub_removes_a_token_that_lives_only_in_the_key_store(
        tmp_path, monkeypatch) -> None:
    keyring.set_password(*KEY, BOT)
    monkeypatch.setenv("SPYGLASS_DATA_DIR", str(tmp_path))
    sent: list[bytes] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    # No settings are passed, so chat_json loads its own, which is the backstop path.
    openrouter.chat_json([{"role": "user", "content": f"the reader pasted {BOT} here"}],
                         {"name": "x", "schema": {}}, model="m", api_key="k",
                         transport=httpx.MockTransport(answer))
    assert sent and BOT.encode() not in sent[0] and b"[removed]" in sent[0]


# ---- 2. an unreadable key store keeps what is loaded --------------------------------------------


def test_an_unreadable_key_store_keeps_the_loaded_token_and_logs_one_line(
        tmp_path, monkeypatch, caplog) -> None:
    keyring.set_password(*KEY, BOT)
    settings = Settings(_env_file=None, data_dir=tmp_path)
    sync_connector_secrets(settings)
    monkeypatch.setattr(keyring, "get_password",
                        lambda *a: (_ for _ in ()).throw(keyring.errors.KeyringError("locked")))
    with caplog.at_level(logging.DEBUG):
        sync_connector_secrets(settings)
    assert settings.slack_bot_token == BOT
    assert connector_secret(settings, "slack_bot_token") == (BOT, "keyring")
    lines = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(lines) == 1 and BOT not in caplog.text


def test_a_sync_never_sets_a_secret_to_none_on_the_way(tmp_path) -> None:
    keyring.set_password(*KEY, BOT)
    keyring.set_password("spyglass", "connector:raindrop_token", DROP)

    class Recorder(SimpleNamespace):
        """Settings stand-in that records every assignment."""

        def __setattr__(self, name, value):
            self.__dict__.setdefault("log", []).append((name, value))
            super().__setattr__(name, value)

    settings = Recorder(keyring_service="spyglass", slack_bot_token=None, slack_app_token=None,
                        gmail_app_password=None, raindrop_token=None)
    sync_connector_secrets(settings)
    settings.log.clear()
    sync_connector_secrets(settings)  # a second pass over unchanged values
    assert [(n, v) for n, v in settings.log if v is None] == []
    assert settings.slack_bot_token == BOT and settings.raindrop_token == DROP


# ---- 3. a secret is plain printable text --------------------------------------------------------


@pytest.mark.parametrize("value", ["two words", "tab\there", "line\nbreak", "naïve-token",
                                   "emoji-\U0001F600", "zero​width"])
def test_a_secret_with_white_space_or_odd_characters_is_refused_and_nothing_is_stored(
        rig, value) -> None:
    client, _, data = rig
    response = client.put("/api/radar/plugins/slack", json={"fields": {
        "slack_bot_token": BOT, "slack_app_token": value}})
    assert response.status_code == 422
    assert "no spaces" in response.json()["detail"]
    assert value not in response.text
    assert keyring.get_password(*KEY) is None and not (data / "settings.json").exists()


def test_the_ends_of_a_pasted_secret_are_trimmed(rig) -> None:
    client, settings, _ = rig
    assert client.put("/api/radar/plugins/raindrop",
                      json={"fields": {"raindrop_token": f"  {DROP}\n"}}).status_code == 200
    assert settings.raindrop_token == DROP


# ---- 4. the Test call leaves nothing behind ------------------------------------------------------


def test_a_test_past_its_time_limit_leaves_no_thread_behind(rig, monkeypatch) -> None:
    client, _, _ = rig
    store_slack(client)
    before = {t.ident for t in threading.enumerate()}

    def slow(request):
        import time
        time.sleep(0.3)
        return json_reply({"ok": True})

    monkeypatch.setattr(plugin_check, "TRANSPORT", web(slow))
    monkeypatch.setattr(plugin_check, "TEST_SECONDS", 0.1)
    body = client.post("/api/radar/plugins/slack/test").json()
    assert body == {"ok": False, "message": plugin_check.TOO_LONG}
    assert [t for t in threading.enumerate() if t.ident not in before and t.name == "plugin-test"] == []


def test_the_requests_use_the_clients_own_time_limit(rig, monkeypatch) -> None:
    client, _, _ = rig
    store_slack(client)
    seen: list[dict] = []

    def look(request: httpx.Request) -> httpx.Response:
        seen.append(request.extensions["timeout"])
        return json_reply({"ok": True, "messages": []})

    monkeypatch.setattr(plugin_check, "TRANSPORT", web(look))
    client.post("/api/radar/plugins/slack/test")
    # Every request has a finite limit of its own; the bot-token calls use the test's 8 seconds
    # and the live-connection call keeps the 15 seconds of the code that opens that connection.
    assert len(seen) == 3 and all(0 < t["read"] <= 15 for t in seen)
    assert [t["read"] for t in seen[:2]] == [plugin_check.REQUEST_SECONDS] * 2


def test_a_second_test_of_the_same_connector_is_refused_while_one_runs(rig, monkeypatch) -> None:
    client, _, _ = rig
    store_slack(client)
    started, release = threading.Event(), threading.Event()

    def hold(request):
        started.set()
        release.wait(5)
        return json_reply({"ok": True, "messages": []})

    monkeypatch.setattr(plugin_check, "TRANSPORT", web(hold))
    first: list = []
    worker = threading.Thread(
        target=lambda: first.append(client.post("/api/radar/plugins/slack/test")))
    worker.start()
    try:
        assert started.wait(5)
        again = client.post("/api/radar/plugins/slack/test")
        assert again.status_code == 409 and "already running" in again.json()["detail"]
        assert client.post("/api/radar/plugins/raindrop/test").status_code == 200  # another one
    finally:
        release.set()
        worker.join(10)
    assert first and first[0].status_code == 200
    assert client.post("/api/radar/plugins/slack/test").status_code == 200  # free again


# ---- 5. a saved key can be removed ---------------------------------------------------------------


def test_null_removes_a_saved_key_from_the_store_and_the_running_settings(rig) -> None:
    client, settings, _ = rig
    store_slack(client)
    response = client.put("/api/radar/plugins/slack", json={"fields": {"slack_app_token": None}})
    assert response.status_code == 200
    assert keyring.get_password("spyglass", "connector:slack_app_token") is None
    assert keyring.get_password(*KEY) == BOT  # the other key stays
    assert settings.slack_app_token is None and settings.slack_bot_token == BOT
    token = field(response.json(), "slack_app_token")
    assert token["set"] is False and token["source"] is None and token["value"] is None


def test_removing_the_only_key_makes_the_connector_need_a_key_again(rig) -> None:
    client, settings, _ = rig
    client.put("/api/radar/plugins/raindrop", json={"fields": {"raindrop_token": DROP}})
    row = client.put("/api/radar/plugins/raindrop", json={"fields": {"raindrop_token": None}}).json()
    assert row["state"] == "needs_key" and settings.raindrop_token is None
    assert DROP not in client.get("/api/radar/plugins").text


def test_an_empty_string_still_means_unchanged_and_removing_nothing_is_fine(rig) -> None:
    client, _, _ = rig
    store_slack(client)
    client.put("/api/radar/plugins/slack", json={"fields": {"slack_bot_token": ""}})
    assert keyring.get_password(*KEY) == BOT
    assert client.put("/api/radar/plugins/mail", json={"fields": {
        "gmail_app_password": None}}).status_code == 200  # nothing was saved: nothing to do


def test_a_key_from_the_environment_cannot_be_removed(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("SPYGLASS_RAINDROP_TOKEN", "from-the-environment")
    settings = Settings(_env_file=None, data_dir=tmp_path, radar_scheduler=False)
    with TestClient(create_app(settings, skip_startup_embed=True, radar=True)) as client:
        response = client.put("/api/radar/plugins/raindrop",
                              json={"fields": {"raindrop_token": None}})
        assert response.status_code == 422 and "outside Spyglass" in response.json()["detail"]
        assert client.app.state.settings.raindrop_token == "from-the-environment"


def test_a_removal_is_undone_when_a_later_part_of_the_save_fails(rig, monkeypatch) -> None:
    client, _, _ = rig
    store_slack(client)

    real = keyring.set_password

    def refuse(service, name, value):
        if name == "connector:slack_bot_token":
            raise keyring.errors.KeyringError("down")
        real(service, name, value)  # the undo must still work

    monkeypatch.setattr(keyring, "set_password", refuse)
    response = client.put("/api/radar/plugins/slack", json={"fields": {
        "slack_app_token": None, "slack_bot_token": "synthetic-replacement"}})
    assert response.status_code == 503
    assert keyring.get_password("spyglass", "connector:slack_app_token") == APP
    assert keyring.get_password(*KEY) == BOT


def test_the_capture_jobs_are_refreshed_after_a_removal(rig) -> None:
    client, _, _ = rig
    store_slack(client)
    calls: list[str] = []
    client.app.state.radar_scheduler = SimpleNamespace(
        refresh_capture_sources=lambda: calls.append("refresh"), stop=lambda **k: True)
    client.put("/api/radar/plugins/slack", json={"fields": {"slack_app_token": None}})
    assert calls == ["refresh"]
