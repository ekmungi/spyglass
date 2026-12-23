"""The plugin's tool server and its conversation with the running service."""

import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from spyglass_service import __version__
from spyglass_service.launch import command, helper, starter
from spyglass_service.launch.helper import OWN_TOOLS, TOOLS_FILE, Helper
from spyglass_service.launch.relay import Relay, RelayError
from spyglass_service.launch.settings_file import LaunchSettings, save_settings
from spyglass_service.launch.starter import FAILED, RUNNING, STOPPED, Outcome

REPO = Path(__file__).resolve().parents[2]
RUNS = Outcome(RUNNING, "Spyglass runs.", "http://127.0.0.1:7790/", "0.84.0")
CLOSED = Outcome(STOPPED, "Spyglass is not running.")


class Stand:
    """A starter with fixed answers that counts the starts."""

    def __init__(self, home: Path, now: Outcome = RUNS, started: Outcome = RUNS) -> None:
        self.home, self.now, self.started, self.starts = home, now, started, 0
        save_settings(LaunchSettings(data_dir=home / "data", port=7790), home / "config.json")

    def ensure_running(self) -> Outcome:
        self.starts += 1
        return self.started

    def status(self) -> Outcome:
        return self.now

    def stop(self) -> Outcome:
        return Outcome(STOPPED, "Spyglass has stopped.")


class Passed:
    """A relay that answers with what it was given."""

    def __init__(self, problem: str = "") -> None:
        self.problem, self.messages = problem, []

    def call(self, port: int, message: dict) -> dict:
        if self.problem:
            raise RelayError(self.problem)
        self.messages.append((port, message))
        return {"jsonrpc": "2.0", "id": message["id"], "result": {"passed": True}}


def ask(method: str, ident: int = 1, **params) -> dict:
    """A request of the session."""
    return {"jsonrpc": "2.0", "id": ident, "method": method, "params": params}


# --- what the helper answers itself --------------------------------------------------------------

def test_the_greeting_names_the_plugin_and_its_version(tmp_path: Path) -> None:
    told = Helper(Stand(tmp_path)).answer(ask("initialize", protocolVersion="2025-03-26"))["result"]
    assert told["protocolVersion"] == "2025-03-26"
    assert told["serverInfo"]["version"] == __version__ and "open_spyglass" in told["instructions"]


def test_the_tools_are_listed_without_starting_anything(tmp_path: Path) -> None:
    stand = Stand(tmp_path, CLOSED)
    listed = Helper(stand).answer(ask("tools/list"))["result"]["tools"]
    names = [tool["name"] for tool in listed]
    assert names[:3] == ["open_spyglass", "spyglass_status", "stop_spyglass"]
    assert "radar_today" in names and len(names) == len(set(names)) and stand.starts == 0


def test_notifications_and_unknown_methods(tmp_path: Path) -> None:
    server = Helper(Stand(tmp_path))
    assert server.answer({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert server.answer(ask("ping"))["result"] == {}
    assert server.answer(ask("prompts/list"))["error"]["code"] == helper.UNKNOWN_METHOD
    assert server.answer(["no"])["error"]["code"] == helper.INVALID_REQUEST


def test_opening_shows_the_page_only_when_it_is_there(tmp_path: Path) -> None:
    shown = []
    said = Helper(Stand(tmp_path), show=shown.append).answer(ask("tools/call", name="open_spyglass"))
    assert said["result"]["isError"] is False and shown == [RUNS.url]
    failed = Stand(tmp_path, started=Outcome(FAILED, "No uv."))
    said = Helper(failed, show=shown.append).answer(ask("tools/call", name="open_spyglass"))
    assert said["result"] == {"content": [{"type": "text", "text": "No uv."}], "isError": True}
    assert len(shown) == 1


def test_status_and_stop_never_start_it(tmp_path: Path) -> None:
    stand = Stand(tmp_path, CLOSED)
    for name in ("spyglass_status", "stop_spyglass"):
        assert Helper(stand).answer(ask("tools/call", name=name))["result"]["isError"] is False
    assert stand.starts == 0


# --- what it passes on ----------------------------------------------------------------------------

def test_any_other_tool_starts_spyglass_and_is_passed_on(tmp_path: Path) -> None:
    stand, relay = Stand(tmp_path), Passed()
    message = ask("tools/call", 7, name="radar_today", arguments={})
    assert Helper(stand, relay).answer(message)["result"] == {"passed": True}
    assert stand.starts == 1 and relay.messages == [(7790, message)]


def test_a_tool_says_why_spyglass_cannot_be_used(tmp_path: Path) -> None:
    stand = Stand(tmp_path, started=Outcome("installing", "It is being installed."))
    said = Helper(stand, Passed()).answer(ask("tools/call", name="radar_today"))["result"]
    assert said["isError"] is True and said["content"][0]["text"] == "It is being installed."
    said = Helper(Stand(tmp_path), Passed("no answer")).answer(ask("tools/call", name="radar_today"))
    assert said["result"]["isError"] is True and said["result"]["content"][0]["text"] == "no answer"


def test_the_items_are_offered_only_while_it_runs(tmp_path: Path) -> None:
    closed = Stand(tmp_path, CLOSED)
    server = Helper(closed, Passed())
    assert server.answer(ask("resources/list"))["result"] == {"resources": []}
    assert "error" in server.answer(ask("resources/read", uri="spyglass://item/1"))
    assert closed.starts == 0
    assert Helper(Stand(tmp_path), Passed()).answer(ask("resources/list"))["result"] == {"passed": True}
    silent = Helper(Stand(tmp_path), Passed("no answer"))
    assert silent.answer(ask("resources/list"))["result"] == {"resources": []}
    assert silent.answer(ask("resources/read"))["error"]["message"] == "no answer"


def test_a_failure_inside_the_helper_is_an_answer_too(tmp_path: Path) -> None:
    stand = Stand(tmp_path)
    stand.ensure_running = lambda: 1 / 0
    said = Helper(stand, Passed()).answer(ask("tools/call", name="radar_today"))
    assert said["error"]["code"] == helper.INTERNAL_ERROR


def test_a_session_is_served_line_by_line(tmp_path: Path) -> None:
    lines = [json.dumps(ask("ping", 1)), "", "not json", json.dumps(ask("tools/call", 2, name="radar_today"))]
    answers = io.StringIO()
    server = Helper(Stand(tmp_path), Passed())
    server.serve(iter(f"{line}\n" for line in lines), answers)
    from spyglass_service.launch.health import wait_until

    assert wait_until(lambda: answers.getvalue().count("\n") == 3, 5)
    said = [json.loads(line) for line in answers.getvalue().splitlines()]
    assert {one["id"] for one in said} == {1, 2, None}


# --- the conversation with the service ------------------------------------------------------------

def _service(sessions: list[str]):
    """The answers of a tool server that hands out the ids in `sessions`, one per greeting."""
    known: set[str] = set()

    def answer(body: str, headers):
        message = json.loads(body)
        if message["method"] == "initialize":
            ident = sessions.pop(0)
            known.clear()
            known.add(ident)
            return 200, json.dumps({"id": message["id"], "result": {}}), {"Mcp-Session-Id": ident}
        if headers.get("Mcp-Session-Id") not in known:
            return 404, "{}"
        if "id" not in message:
            return 202, ""
        stream = ("event: message\ndata: " + json.dumps({"method": "notifications/progress"}) + "\n\n"
                  "event: message\ndata: " + json.dumps({"id": message["id"], "result": {"text": "ü"}})
                  + "\n\n")
        return 200, stream, {"Content-Type": "text/event-stream"}

    answer.known = known
    return answer


def test_one_greeting_serves_all_calls_of_a_session(web) -> None:
    web.answers["/mcp/"] = _service(["a"])
    relay = Relay()
    for ident in (1, 2):
        assert relay.call(web.port, ask("tools/call", ident))["result"] == {"text": "ü"}
    methods = [json.loads(seen[3])["method"] for seen in web.seen]
    assert methods == ["initialize", "notifications/initialized", "tools/call", "tools/call"]


def test_a_restarted_service_is_greeted_again(web) -> None:
    web.answers["/mcp/"] = answer = _service(["a", "b"])
    relay = Relay()
    relay.call(web.port, ask("tools/call", 1))
    answer.known.clear()  # a restarted service knows no session
    assert relay.call(web.port, ask("tools/call", 2))["id"] == 2


def test_a_message_waits_while_the_service_is_still_starting(web, monkeypatch) -> None:
    """The service answers before its database is checked, and refuses every message until then."""
    good, refusals = _service(["a"]), [1, 2, 3]
    starting = (503, json.dumps({"detail": "Still starting", "status": "starting"}))
    web.answers["/mcp/"] = lambda body, headers: (
        starting if refusals and refusals.pop() else good(body, headers))
    assert Relay().call(web.port, ask("tools/call", 1))["result"] == {"text": "ü"}
    monkeypatch.setattr("spyglass_service.launch.relay.STARTING_WAIT_S", 0.0)
    web.answers["/mcp/"] = starting
    with pytest.raises(RelayError, match="still starting"):
        Relay().call(web.port, ask("tools/call", 2))


def test_a_service_that_fails_is_reported(web, free_port: int) -> None:
    web.answers["/mcp/"] = _service(["a"])
    relay = Relay()
    relay.call(web.port, ask("tools/call", 1))
    web.answers["/mcp/"] = (500, "broken")
    with pytest.raises(RelayError, match="500"):
        relay.call(web.port, ask("tools/call", 2))
    with pytest.raises(RelayError, match="did not answer"):
        Relay().call(free_port, ask("tools/call", 3))


def test_an_answer_that_breaks_off_is_reported(web) -> None:
    good = _service(["a"])
    web.answers["/mcp/"] = lambda body, headers: (
        (200, "data: {}\n", {"Content-Type": "text/event-stream"})
        if json.loads(body)["method"] == "tools/call" else good(body, headers))
    with pytest.raises(RelayError, match="broke off"):
        Relay().call(web.port, ask("tools/call", 1))


# --- the script and its files ----------------------------------------------------------------------

def test_the_tool_list_is_the_services_own() -> None:
    """When this fails, run `uv run python scripts/make_tools_file.py`."""
    import asyncio
    import tempfile

    spec = importlib.util.spec_from_file_location("make_tools_file", REPO / "scripts" / "make_tools_file.py")
    maker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maker)
    with tempfile.TemporaryDirectory() as folder:
        tools = asyncio.run(maker.service_tools(Path(folder)))
    assert TOOLS_FILE.read_text(encoding="utf-8") == maker.as_text(tools)
    assert not {tool["name"] for tool in tools} & {tool["name"] for tool in OWN_TOOLS}


def test_the_script_needs_nothing_but_python(tmp_path: Path) -> None:
    """The helper runs before any package is installed: -S -E -I hide the packages of this test."""
    script = REPO / "src" / "spyglass_service" / "launch" / "command.py"
    messages = "\n".join(json.dumps(m) for m in (ask("initialize", 1), ask("tools/list", 2))) + "\n"
    done = subprocess.run([sys._base_executable, "-I", "-S", str(script), "tools"], input=messages,
                          capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
    assert done.stderr == "" and done.returncode == 0
    told = [json.loads(line) for line in done.stdout.splitlines()]
    assert [one["id"] for one in told] == [1, 2] and len(told[1]["result"]["tools"]) > 50


def test_another_home_folder_never_takes_over_the_real_settings(monkeypatch, tmp_path: Path) -> None:
    """Windows starts the background installation without the session's variables, so only `--home`
    tells it that this is not the usual folder."""
    older = tmp_path / "Local" / "Spyglass" / "desktop.json"
    older.parent.mkdir(parents=True)
    older.write_text(json.dumps({"data_dir": str(tmp_path / "real data"), "port": 7791}), encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    command.main(["status", "--home", str(tmp_path / "test home")])
    assert not (tmp_path / "test home" / "config.json").exists()


def test_the_usual_home_folder_does_take_them_over(monkeypatch, tmp_path: Path) -> None:
    older = tmp_path / "Local" / "Spyglass" / "desktop.json"
    older.parent.mkdir(parents=True)
    older.write_text(json.dumps({"data_dir": str(tmp_path / "real data"), "port": 7791}), encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "me")
    command.main(["status", "--home", str(tmp_path / "me" / ".spyglass")])
    assert "real data" in (tmp_path / "me" / ".spyglass" / "config.json").read_text(encoding="utf-8")


def test_the_command_line_does_what_the_tools_do(monkeypatch, capsys, tmp_path: Path) -> None:
    class Fake(Stand):
        def __init__(self, home: Path) -> None:
            super().__init__(home, CLOSED, Outcome(FAILED, "No uv."))

        def set_up_and_start(self) -> Outcome:
            return RUNS

    monkeypatch.setattr(starter, "Starter", Fake)
    assert command.main(["status", "--home", str(tmp_path)]) == 0
    assert command.main(["setup", "--home", str(tmp_path)]) == 0
    assert command.main(["open", "--home", str(tmp_path)]) == 1
    assert capsys.readouterr().out.splitlines() == [CLOSED.message, RUNS.message, "No uv."]
