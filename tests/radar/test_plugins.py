"""The plug-ins list, saving a connector's keys in the key store, and the Test call.

Every test runs on the in-memory key store from the shared fixture, a scratch data folder and a
fake network, so nothing touches the real key store, the real services or a real account.
"""

import imaplib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import httpx
import keyring
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.models import RunLog
from spyglass_service.radar import plugin_check, privacy
from spyglass_service.radar.connector_secrets import (
    connector_secret,
    entry_name,
    sync_connector_secrets,
)
from spyglass_service.radar.setup_state import _from_you_channel

BOT = "xoxb-synthetic-bot-token-0001"
APP = "xapp-synthetic-app-token-0002"
PASSWORD = "synthetic-app-password"
DROP = "synthetic-raindrop-token-0003"
IDS = ["feed_reader", "web_reader", "file_reader", "news_search", "slack", "mail", "raindrop",
       "video_transcriber"]
FOREIGN = {"Origin": "https://news.example.com", "Sec-Fetch-Site": "cross-site"}
ENV_NAMES = ("SLACK_BOT_TOKEN", "SLACK_APP_TOKEN", "GMAIL_APP_PASSWORD")


@pytest.fixture(autouse=True)
def _no_secrets_in_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """No connector key from the environment unless a test sets one."""
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(f"SPYGLASS_{name}", raising=False)
    monkeypatch.delenv("SPYGLASS_RAINDROP_TOKEN", raising=False)


@pytest.fixture
def rig(tmp_path: Path):
    """A running app on a scratch folder; yields (client, settings, data folder)."""
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    with TestClient(create_app(settings, skip_startup_embed=True, radar=True)) as client:
        yield client, client.app.state.settings, tmp_path / "data"


def plugin(client: TestClient, plugin_id: str) -> dict:
    """One row of the list."""
    return next(r for r in client.get("/api/radar/plugins").json() if r["id"] == plugin_id)


def field(row: dict, name: str) -> dict:
    """One field of a row's form."""
    return next(f for f in row["fields"] if f["name"] == name)


def store_slack(client: TestClient) -> dict:
    """Save a complete Slack set-up through the address."""
    response = client.put("/api/radar/plugins/slack", json={"fields": {
        "slack_bot_token": BOT, "slack_app_token": APP, "slack_capture_channel": "C0123456789"}})
    assert response.status_code == 200, response.text
    return response.json()


# ---- the list ---------------------------------------------------------------------------------


def test_the_list_has_the_eight_plugins_in_order_with_the_agreed_shape(rig) -> None:
    client, _, _ = rig
    rows = client.get("/api/radar/plugins").json()
    assert [r["id"] for r in rows] == IDS
    assert [r["name"] for r in rows] == [
        "Feed reader", "Web page reader", "File reader", "News search", "Slack connector",
        "Mail connector", "Raindrop connector", "Video transcriber"]
    for row in rows:
        assert set(row) == {"id", "name", "state", "reason", "summary", "used_by", "needs",
                            "fields", "guide"}
        assert row["state"] in {"ready", "needs_key", "not_installed", "failing"}
        assert row["summary"].endswith(".") and row["used_by"]


def test_the_built_in_readers_are_ready_and_have_no_form(rig) -> None:
    client, _, _ = rig
    for plugin_id in ("feed_reader", "web_reader", "file_reader", "news_search"):
        row = plugin(client, plugin_id)
        assert (row["state"], row["reason"], row["needs"], row["fields"], row["guide"]) == (
            "ready", None, [], [], [])


def test_the_sentences_follow_the_mock_up(rig) -> None:
    client, _, _ = rig
    row = plugin(client, "slack")
    assert row["summary"] == "Reads the links you post in one Slack channel."
    assert row["used_by"] == "Following, Sent by you"
    assert plugin(client, "web_reader")["used_by"] == "the assistants and the reader"


def test_the_connectors_need_a_key_and_say_what_is_missing(rig) -> None:
    client, _, _ = rig
    slack, mail, raindrop = (plugin(client, i) for i in ("slack", "mail", "raindrop"))
    assert slack["state"] == mail["state"] == raindrop["state"] == "needs_key"
    assert slack["needs"] == ["The bot token from Slack.", "The ID of the Slack channel."]
    assert mail["needs"] == ["Your Gmail address.", "An app password from Google."]
    assert raindrop["needs"] == ["An access token from Raindrop."]


def test_each_connector_form_and_guide(rig) -> None:
    client, _, _ = rig
    slack = plugin(client, "slack")
    assert [(f["name"], f["secret"], f["required"]) for f in slack["fields"]] == [
        ("slack_bot_token", True, True), ("slack_app_token", True, False),
        ("slack_capture_channel", False, True)]
    mail = plugin(client, "mail")
    assert [(f["name"], f["secret"]) for f in mail["fields"]] == [
        ("gmail_address", False), ("gmail_app_password", True),
        ("gmail_newsletter_label", False), ("gmail_capture_label", False)]
    assert field(mail, "gmail_newsletter_label")["value"] == "Newsletters"
    assert [f["name"] for f in plugin(client, "raindrop")["fields"]] == ["raindrop_token"]
    for row in (slack, mail, plugin(client, "raindrop")):
        assert len(row["guide"]) >= 4 and all(step.endswith(".") for step in row["guide"])
        for f in row["fields"]:
            assert set(f) == {"name", "label", "secret", "value", "set", "source", "help",
                              "required"}


def test_the_video_transcriber_says_what_to_install(rig, monkeypatch, tmp_path) -> None:
    client, settings, _ = rig
    monkeypatch.setattr("spyglass_service.yt_discovery.discover_yt_transcribe", lambda *a, **k: None)
    settings.yt_transcribe_cmd = ""
    row = plugin(client, "video_transcriber")
    assert row["state"] == "not_installed" 
    # The bare name belongs to another program on the public package index.
    assert 'uv tool install "yt-transcribe @ https://github.com/ekmungi/youtube-transcribe/' in row["needs"][0]
    program = tmp_path / "yt-transcribe.exe"
    program.write_text("x")
    settings.yt_transcribe_cmd = str(program)
    assert plugin(client, "video_transcriber")["state"] == "ready"


# ---- the secret lookup --------------------------------------------------------------------------


def test_connector_secret_prefers_the_environment_and_reports_it(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("SPYGLASS_RAINDROP_TOKEN", "from-the-environment")
    settings = Settings(_env_file=None, data_dir=tmp_path)
    keyring.set_password("spyglass", entry_name("raindrop_token"), "from-the-key-store")
    sync_connector_secrets(settings)
    assert connector_secret(settings, "raindrop_token") == ("from-the-environment", "env")
    assert settings.raindrop_token == "from-the-environment"


def test_connector_secret_reads_the_key_store_and_none_when_nowhere(tmp_path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path)
    assert connector_secret(settings, "slack_bot_token") == (None, None)
    keyring.set_password("spyglass", "connector:slack_bot_token", BOT)
    assert connector_secret(settings, "slack_bot_token") == (BOT, "keyring")


def test_connector_secret_refuses_a_name_that_is_not_a_connector_secret(tmp_path) -> None:
    with pytest.raises(ValueError):
        connector_secret(Settings(_env_file=None, data_dir=tmp_path), "openrouter_api_key")


def test_the_key_store_entries_use_the_service_name_of_the_settings(tmp_path) -> None:
    keyring.set_password("spyglass-test", "connector:raindrop_token", DROP)
    other = Settings(_env_file=None, data_dir=tmp_path, keyring_service="spyglass-test")
    assert connector_secret(other, "raindrop_token") == (DROP, "keyring")
    assert connector_secret(Settings(_env_file=None, data_dir=tmp_path),
                            "raindrop_token") == (None, None)


def test_sync_fills_the_settings_and_clears_a_removed_entry(tmp_path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path)
    keyring.set_password("spyglass", "connector:raindrop_token", DROP)
    sync_connector_secrets(settings)
    assert settings.raindrop_token == DROP
    keyring.delete_password("spyglass", "connector:raindrop_token")
    sync_connector_secrets(settings)
    assert settings.raindrop_token is None


def test_the_set_up_check_counts_a_key_that_is_only_in_the_key_store(tmp_path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path)  # never synced: the lookup must find it
    assert _from_you_channel(settings) is False
    keyring.set_password("spyglass", "connector:raindrop_token", DROP)
    assert _from_you_channel(settings) is True


# ---- saving -------------------------------------------------------------------------------------


def test_a_saved_secret_lands_in_the_key_store_and_nowhere_else(rig, caplog) -> None:
    client, settings, data = rig
    with caplog.at_level(logging.DEBUG):
        response = client.put("/api/radar/plugins/raindrop",
                              json={"fields": {"raindrop_token": DROP}})
    assert response.status_code == 200
    assert keyring.get_password("spyglass", "connector:raindrop_token") == DROP
    assert DROP not in response.text and DROP not in client.get("/api/radar/plugins").text
    assert DROP not in caplog.text
    for path in data.rglob("*"):
        if path.is_file() and path.suffix != ".db":
            assert DROP.encode() not in path.read_bytes(), path
    row = response.json()
    assert row["state"] == "ready" and row["needs"] == []
    token = field(row, "raindrop_token")
    assert token["value"] is None and token["set"] is True and token["source"] == "keyring"
    assert settings.raindrop_token == DROP  # every existing reader sees it


def test_the_database_holds_no_copy_of_a_saved_secret(rig) -> None:
    client, _, data = rig
    store_slack(client)
    raw = (data / "spyglass.db").read_bytes()
    assert BOT.encode() not in raw and APP.encode() not in raw


def test_a_secret_saved_through_the_form_is_scrubbed_from_log_lines(rig) -> None:
    client, settings, _ = rig
    store_slack(client)
    line = f"Slack answered badly to {BOT} and then to {APP}"
    clean = privacy.scrub(line, settings)
    assert BOT not in clean and APP not in clean and clean.count("[removed]") == 2


def test_the_outgoing_check_sees_a_saved_secret(rig) -> None:
    client, settings, _ = rig
    store_slack(client)
    from spyglass_service.radar.egress import destinations_for

    slack = next(d for d in destinations_for(settings) if d["key"] == "slack")
    assert slack["enabled"] is True


def test_an_empty_or_missing_secret_is_left_unchanged(rig) -> None:
    client, _, _ = rig
    store_slack(client)
    response = client.put("/api/radar/plugins/slack", json={"fields": {
        "slack_bot_token": "", "slack_capture_channel": "C0999999999"}})
    assert response.status_code == 200
    assert keyring.get_password("spyglass", "connector:slack_bot_token") == BOT
    assert keyring.get_password("spyglass", "connector:slack_app_token") == APP
    assert field(response.json(), "slack_capture_channel")["value"] == "C0999999999"


def test_other_fields_are_saved_the_way_the_settings_page_saves_them(rig) -> None:
    client, settings, data = rig
    response = client.put("/api/radar/plugins/mail", json={"fields": {
        "gmail_address": "reader@example.com", "gmail_app_password": PASSWORD,
        "gmail_newsletter_label": "News", "gmail_capture_label": "Links"}})
    assert response.status_code == 200
    overlay = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert overlay == {"gmail_address": "reader@example.com", "gmail_newsletter_label": "News",
                       "gmail_capture_label": "Links"}
    assert PASSWORD not in (data / "settings.json").read_text(encoding="utf-8")
    assert client.get("/api/settings").json()["gmail_address"] == "reader@example.com"
    assert settings.gmail_app_password == PASSWORD
    row = response.json()
    assert row["state"] == "ready" and field(row, "gmail_address")["value"] == "reader@example.com"


def test_an_empty_label_falls_back_to_its_default_value(rig) -> None:
    client, settings, data = rig
    response = client.put("/api/radar/plugins/mail", json={"fields": {
        "gmail_address": "reader@example.com", "gmail_app_password": PASSWORD,
        "gmail_newsletter_label": "  ", "gmail_capture_label": ""}})
    assert response.status_code == 200, response.text
    overlay = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert overlay["gmail_newsletter_label"] == "Newsletters"
    assert overlay["gmail_capture_label"] == "Spyglass"
    assert settings.gmail_newsletter_label == "Newsletters"


def test_the_mail_app_password_is_stored_without_the_spaces_google_shows(rig) -> None:
    client, settings, _ = rig
    response = client.put("/api/radar/plugins/mail", json={"fields": {
        "gmail_address": "reader@example.com", "gmail_app_password": "abcd efgh	ijkl mnop"}})
    assert response.status_code == 200, response.text
    assert keyring.get_password("spyglass", "connector:gmail_app_password") == "abcdefghijklmnop"
    assert settings.gmail_app_password == "abcdefghijklmnop"


def test_another_secret_with_a_space_is_still_refused(rig) -> None:
    client, _, _ = rig
    response = client.put("/api/radar/plugins/slack", json={"fields": {
        "slack_bot_token": "xoxb-one two"}})
    assert response.status_code == 422 and "no spaces" in response.json()["detail"]
    assert keyring.get_password("spyglass", "connector:slack_bot_token") is None


def test_a_key_from_the_environment_cannot_be_changed_here(rig, monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("SPYGLASS_RAINDROP_TOKEN", "from-the-environment")
    settings = Settings(_env_file=None, data_dir=tmp_path / "env", radar_scheduler=False)
    with TestClient(create_app(settings, skip_startup_embed=True, radar=True)) as client:
        token = field(plugin(client, "raindrop"), "raindrop_token")
        assert token["source"] == "env" and token["set"] is True and token["value"] is None
        response = client.put("/api/radar/plugins/raindrop",
                              json={"fields": {"raindrop_token": DROP}})
        assert response.status_code == 422
        assert "outside Spyglass" in response.json()["detail"]
        assert keyring.get_password("spyglass", "connector:raindrop_token") is None
        assert "from-the-environment" not in client.get("/api/radar/plugins").text


def test_an_unknown_plugin_answers_404(rig) -> None:
    client, _, _ = rig
    assert client.put("/api/radar/plugins/nope", json={"fields": {}}).status_code == 404
    assert client.post("/api/radar/plugins/nope/test").status_code == 404


def test_a_built_in_plugin_has_no_form_to_save(rig) -> None:
    client, _, _ = rig
    response = client.put("/api/radar/plugins/feed_reader", json={"fields": {"x": "y"}})
    assert response.status_code == 422 and "nothing to set up" in response.json()["detail"]


@pytest.mark.parametrize("plugin_id, fields, words", [
    ("slack", {"slack_capture_channel": "#general"}, "letters and digits"),
    ("mail", {"gmail_address": "not an address"}, "name@example.com"),
    ("mail", {"gmail_capture_label": 5}, "must be text"),
    ("slack", {"slack_app_token": "two\nlines"}, "no spaces"),
    ("slack", {"something_else": "x"}, "not a setting"),
])
def test_a_bad_field_answers_422_with_a_sentence_and_stores_nothing(
        rig, plugin_id, fields, words) -> None:
    client, _, data = rig
    good = ({"slack_bot_token": BOT} if plugin_id == "slack"
            else {"gmail_app_password": PASSWORD, "gmail_address": "reader@example.com"})
    response = client.put(f"/api/radar/plugins/{plugin_id}", json={"fields": {**good, **fields}})
    assert response.status_code == 422, response.text
    assert words in response.json()["detail"]
    assert keyring.get_password("spyglass", "connector:slack_bot_token") is None
    assert keyring.get_password("spyglass", "connector:gmail_app_password") is None
    assert not (data / "settings.json").exists()


def test_a_missing_fields_object_answers_422(rig) -> None:
    client, _, _ = rig
    response = client.put("/api/radar/plugins/slack", json={})
    assert response.status_code == 422 and "object" in response.json()["detail"]


def test_a_key_store_failure_undoes_the_save_and_answers_503(rig, monkeypatch) -> None:
    client, _, data = rig
    calls = []
    real = keyring.set_password

    def flaky(service, name, value):
        calls.append(name)
        if len(calls) == 2:
            raise keyring.errors.KeyringError("down")
        real(service, name, value)

    monkeypatch.setattr(keyring, "set_password", flaky)
    response = client.put("/api/radar/plugins/slack", json={"fields": {
        "slack_bot_token": BOT, "slack_app_token": APP, "slack_capture_channel": "C0123456789"}})
    assert response.status_code == 503
    assert BOT not in response.text
    assert keyring.get_password("spyglass", "connector:slack_bot_token") is None
    assert not (data / "settings.json").exists()


# ---- the guards ---------------------------------------------------------------------------------


def test_the_addresses_refuse_requests_from_other_sites(rig) -> None:
    client, _, _ = rig
    assert client.put("/api/radar/plugins/raindrop", json={"fields": {"raindrop_token": DROP}},
                      headers=FOREIGN).status_code == 403
    assert client.post("/api/radar/plugins/raindrop/test", headers=FOREIGN).status_code == 403
    assert client.get("/api/radar/plugins", headers=FOREIGN).status_code == 403
    assert keyring.get_password("spyglass", "connector:raindrop_token") is None


def test_the_save_needs_a_json_body(rig) -> None:
    client, _, _ = rig
    response = client.put("/api/radar/plugins/raindrop", content=b'{"fields": {}}',
                          headers={"Content-Type": "text/plain"})
    assert response.status_code == 415


# ---- failing ------------------------------------------------------------------------------------


def log_run(client: TestClient, source: str, status: str, detail: str) -> None:
    """Record a collector run the way a cycle does."""
    with Session(client.app.state.engine) as session:
        session.add(RunLog(source=source, status=status, detail=detail,
                           started_at=datetime.now(UTC).replace(tzinfo=None)))
        session.commit()


def test_a_ready_connector_whose_last_run_failed_is_failing_with_the_reason(rig) -> None:
    client, _, _ = rig
    store_slack(client)
    assert plugin(client, "slack")["state"] == "ready"
    log_run(client, "radar:slack", "error", f"Slack error: invalid_auth with {BOT}\nmore lines")
    row = plugin(client, "slack")
    assert row["state"] == "failing"
    assert row["reason"] == "The last run failed: Slack error: invalid_auth with [removed]."
    assert BOT not in json.dumps(row)
    log_run(client, "radar:slack", "ok", "2 links and files captured")
    assert plugin(client, "slack")["state"] == "ready" and plugin(client, "slack")["reason"] is None


def test_a_failing_run_decides_the_built_in_readers_too(rig) -> None:
    client, _, _ = rig
    log_run(client, "rss", "error", "Every feed timed out")
    log_run(client, "radar:news", "skipped", "nothing to search")
    assert plugin(client, "feed_reader")["state"] == "failing"
    assert plugin(client, "feed_reader")["reason"] == "The last run failed: Every feed timed out."
    assert plugin(client, "news_search")["state"] == "ready"


def test_an_old_error_does_not_hide_a_missing_key(rig) -> None:
    client, _, _ = rig
    log_run(client, "raindrop", "error", "Raindrop API returned 401")
    row = plugin(client, "raindrop")
    assert row["state"] == "needs_key" and row["reason"] is None


# ---- the Test call ------------------------------------------------------------------------------


def web(handler):
    """An HTTP transport that answers every request with `handler(request)`."""
    return httpx.MockTransport(handler)


def json_reply(payload: dict, status: int = 200) -> httpx.Response:
    """A JSON answer."""
    return httpx.Response(status, json=payload)


def run(client: TestClient, plugin_id: str) -> dict:
    """Call the Test address and check the shape of the answer."""
    response = client.post(f"/api/radar/plugins/{plugin_id}/test")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"ok", "message"} and isinstance(body["ok"], bool)
    assert BOT not in body["message"] and APP not in body["message"] and DROP not in body["message"]
    return body


def slack_world(*, auth_ok=True, history=None, live_ok=True):
    """A fake Slack that answers the three methods the test calls."""
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"].startswith("Bearer ")
        method = request.url.path.rsplit("/", 1)[-1]
        if method == "auth.test":
            return json_reply({"ok": True} if auth_ok else {"ok": False, "error": "invalid_auth"})
        if method == "conversations.history":
            return json_reply(history if history is not None
                              else {"ok": True, "messages": [{"ts": "1"}, {"ts": "2"}]})
        if method == "apps.connections.open":
            return json_reply({"ok": True, "url": "wss://wss-primary.slack.com/link"} if live_ok
                              else {"ok": False, "error": "invalid_auth"})
        return httpx.Response(404)
    return web(handler)


def test_slack_connected_says_what_it_found(rig, monkeypatch) -> None:
    client, _, _ = rig
    store_slack(client)
    monkeypatch.setattr(plugin_check, "TRANSPORT", slack_world())
    assert run(client, "slack") == {
        "ok": True, "message": "Connected to Slack. Found 2 recent messages in the channel. "
                               "The live connection works."}


def test_slack_without_the_app_token_still_connects(rig, monkeypatch) -> None:
    client, _, _ = rig
    client.put("/api/radar/plugins/slack", json={"fields": {
        "slack_bot_token": BOT, "slack_capture_channel": "C0123456789"}})
    monkeypatch.setattr(plugin_check, "TRANSPORT", slack_world(history={"ok": True, "messages": []}))
    body = run(client, "slack")
    assert body == {"ok": True, "message": "Connected to Slack. The channel has no messages yet."}


def test_slack_wrong_key(rig, monkeypatch) -> None:
    client, _, _ = rig
    store_slack(client)
    monkeypatch.setattr(plugin_check, "TRANSPORT", slack_world(auth_ok=False))
    body = run(client, "slack")
    assert body["ok"] is False and "did not accept the bot token" in body["message"]


def test_slack_channel_not_found(rig, monkeypatch) -> None:
    client, _, _ = rig
    store_slack(client)
    monkeypatch.setattr(plugin_check, "TRANSPORT",
                        slack_world(history={"ok": False, "error": "channel_not_found"}))
    body = run(client, "slack")
    assert body["ok"] is False and "/invite @Spyglass" in body["message"]


def test_slack_wrong_app_token(rig, monkeypatch) -> None:
    client, _, _ = rig
    store_slack(client)
    monkeypatch.setattr(plugin_check, "TRANSPORT", slack_world(live_ok=False))
    body = run(client, "slack")
    assert body["ok"] is False and "app token" in body["message"]


def test_nothing_to_test_yet_says_what_to_add(rig) -> None:
    client, _, _ = rig
    for plugin_id, words in (("slack", "bot token"), ("mail", "Gmail address"),
                             ("raindrop", "access token")):
        body = run(client, plugin_id)
        assert body["ok"] is False and words in body["message"]


def test_no_network_has_its_own_sentence(rig, monkeypatch) -> None:
    client, _, _ = rig
    store_slack(client)

    def down(request):
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(plugin_check, "TRANSPORT", web(down))
    body = run(client, "slack")
    assert body == {"ok": False, "message": "Spyglass could not reach Slack. Check this "
                                            "computer's internet connection."}


def test_a_request_that_times_out_has_the_same_sentence(rig, monkeypatch) -> None:
    client, _, _ = rig
    store_slack(client)

    def stalled(request):
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr(plugin_check, "TRANSPORT", web(stalled))
    assert run(client, "slack")["message"] == plugin_check.TOO_LONG


class FakeMail:
    """A mail connection that knows two labels."""

    def __init__(self, labels: dict[str, int]) -> None:
        self.labels, self.closed = labels, False

    def select(self, quoted: str, readonly: bool = False):
        label = quoted.strip('"')
        if label in self.labels:
            return "OK", [str(self.labels[label]).encode()]
        return "NO", [b"no such label"]

    def logout(self):
        self.closed = True


def save_mail(client: TestClient) -> None:
    """Save a complete mail set-up."""
    client.put("/api/radar/plugins/mail", json={"fields": {
        "gmail_address": "reader@example.com", "gmail_app_password": PASSWORD}})


def test_mail_connected_counts_each_label(rig, monkeypatch) -> None:
    client, _, _ = rig
    save_mail(client)
    conn = FakeMail({"Newsletters": 12, "Spyglass": 1})
    monkeypatch.setattr(plugin_check, "_imap_connect", lambda settings: conn)
    assert run(client, "mail") == {
        "ok": True, "message": "Connected to Gmail. Found 12 messages under Newsletters and "
                               "1 message under Spyglass."}
    assert conn.closed


def test_mail_label_not_found(rig, monkeypatch) -> None:
    client, _, _ = rig
    save_mail(client)
    monkeypatch.setattr(plugin_check, "_imap_connect", lambda s: FakeMail({"Newsletters": 3}))
    body = run(client, "mail")
    assert body["ok"] is False and "no label called Spyglass" in body["message"]


def test_mail_wrong_password(rig, monkeypatch) -> None:
    client, _, _ = rig
    save_mail(client)

    def refuse(settings):
        raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")

    monkeypatch.setattr(plugin_check, "_imap_connect", refuse)
    body = run(client, "mail")
    assert body["ok"] is False and "app password" in body["message"]
    assert PASSWORD not in body["message"]


def test_mail_no_network(rig, monkeypatch) -> None:
    client, _, _ = rig
    save_mail(client)

    def offline(settings):
        raise OSError("name not known")

    monkeypatch.setattr(plugin_check, "_imap_connect", offline)
    assert run(client, "mail")["message"] == ("Spyglass could not reach Gmail. Check this "
                                              "computer's internet connection.")


def test_raindrop_connected_and_wrong_token(rig, monkeypatch) -> None:
    client, _, _ = rig
    client.put("/api/radar/plugins/raindrop", json={"fields": {"raindrop_token": DROP}})
    monkeypatch.setattr(plugin_check, "TRANSPORT",
                        web(lambda r: json_reply({"result": True, "count": 41, "items": []})))
    assert run(client, "raindrop") == {"ok": True,
                                       "message": "Connected to Raindrop. It holds 41 bookmarks."}
    monkeypatch.setattr(plugin_check, "TRANSPORT", web(lambda r: httpx.Response(401)))
    body = run(client, "raindrop")
    assert body["ok"] is False and "did not accept this token" in body["message"]


def test_a_built_in_plugin_test_reports_its_readiness(rig, monkeypatch) -> None:
    client, settings, _ = rig
    assert run(client, "feed_reader") == {"ok": True,
                                          "message": "The feed reader is installed and ready."}
    monkeypatch.setattr("spyglass_service.yt_discovery.discover_yt_transcribe", lambda *a, **k: None)
    settings.yt_transcribe_cmd = ""
    assert run(client, "video_transcriber") == {
        "ok": False, "message": "The video transcriber is not installed."}
