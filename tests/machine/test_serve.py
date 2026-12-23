"""Running the service for a session; a pretended server stands for the real one."""

import io
import json
import os
import sys
import threading
from pathlib import Path

import pytest

from spyglass_service.config import Settings
from spyglass_service.launch.health import Health
from spyglass_service.launch.hold import take_hold
from spyglass_service.launch.settings_file import LaunchSettings, save_settings
from spyglass_service.launch.starter import FAILURE_NAME
from spyglass_service.machine import serve


@pytest.fixture(autouse=True)
def _as_before(monkeypatch):
    """A run changes the folder, the output and the environment of its process; undo all three."""
    folder, out, err = os.getcwd(), sys.stdout, sys.stderr
    opened = []
    redirect = serve.redirect_output

    def redirect_and_note(*given, **more) -> None:
        redirect(*given, **more)
        opened.extend([sys.stdout, sys.stderr])

    monkeypatch.setattr(serve, "redirect_output", redirect_and_note)
    for name in ("SPYGLASS_DATA_DIR", "SPYGLASS_PORT", "SPYGLASS_VAULT_PATH", "SPYGLASS_BROWSER_CHANNEL"):
        monkeypatch.setenv(name, "to be restored")
        monkeypatch.delenv(name)
    yield
    sys.stdout, sys.stderr = out, err
    os.chdir(folder)
    for stream in opened:
        stream.close()


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """A home folder whose settings name an existing data folder."""
    (tmp_path / "data").mkdir()
    save_settings(LaunchSettings(data_dir=tmp_path / "data", port=7790), tmp_path / "config.json")
    return tmp_path


class Server:
    """Records the settings it was built with and whether the data folder was locked."""

    def __init__(self, error: BaseException | None = None) -> None:
        self.error, self.settings, self.locked = error, None, None

    def __call__(self, settings: Settings, on_stop) -> "Server":
        self.settings, self.on_stop = settings, on_stop
        return self

    def run(self) -> None:
        self.locked = take_hold(Path(self.settings.data_dir) / serve.INSTANCE_FILE) is None
        print("one line for the log")
        if self.error is not None:
            raise self.error


def _failure(home: Path) -> str:
    """What the service left for the starter, or an empty text."""
    note = home / FAILURE_NAME
    return json.loads(note.read_text(encoding="utf-8"))["message"] if note.exists() else ""


def test_the_service_runs_on_the_folder_and_port_of_the_settings(home: Path) -> None:
    server = Server()
    assert serve.run(home, server_factory=server) == 0
    assert (Path(server.settings.data_dir), server.settings.port) == (home / "data", 7790)
    assert server.locked is True and _failure(home) == ""
    free = take_hold(home / "data" / serve.INSTANCE_FILE)
    assert free is not None
    free.release()
    assert "one line" in (home / "data" / "service.log").read_text(encoding="utf-8")


def test_a_first_start_makes_its_default_folder(tmp_path: Path) -> None:
    server = Server()
    assert serve.run(tmp_path / "home", server_factory=server) == 0
    assert (tmp_path / "home" / "data").is_dir()
    assert not (tmp_path / "home" / "config.json").exists()  # the reader still chooses the folder


def test_the_service_waits_for_an_older_one_to_leave_the_data(home: Path) -> None:
    """A stopping Spyglass frees its port first and its data some seconds later."""
    hold = take_hold(home / "data" / serve.INSTANCE_FILE)
    threading.Timer(0.5, hold.release).start()
    server = Server()
    assert serve.run(home, server_factory=server) == 0
    assert server.locked is True


def test_a_second_start_does_not_wait_for_one_that_answers(home: Path, monkeypatch) -> None:
    monkeypatch.setattr(serve, "probe_health", lambda port: Health("0.84.0", "plugin"))
    monkeypatch.setattr(serve, "HOLD_WAIT_S", 60.0)
    hold = take_hold(home / "data" / serve.INSTANCE_FILE)
    try:
        assert serve.run(home, server_factory=lambda *given: pytest.fail("started twice")) == 0
    finally:
        hold.release()


def test_a_second_service_on_the_same_data_ends_quietly(home: Path, monkeypatch) -> None:
    monkeypatch.setattr(serve, "HOLD_WAIT_S", 0.0)
    hold = take_hold(home / "data" / serve.INSTANCE_FILE)
    try:
        assert serve.run(home, server_factory=lambda *given: pytest.fail("started twice")) == 0
    finally:
        hold.release()
    assert _failure(home) == ""


def test_a_vanished_data_folder_is_reported_and_not_made_again(home: Path) -> None:
    (home / "data").rmdir()
    assert serve.run(home, server_factory=Server()) == serve.EXIT_FAILED
    assert _failure(home) and not (home / "data").exists()


def test_broken_settings_are_reported(home: Path) -> None:
    (home / "config.json").write_text("{", encoding="utf-8")
    assert serve.run(home, server_factory=Server()) == serve.EXIT_FAILED
    assert "config.json" in _failure(home)


def test_a_busy_port_is_reported(home: Path) -> None:
    assert serve.run(home, server_factory=Server(SystemExit(1))) == serve.EXIT_FAILED
    assert "7790" in _failure(home)


def test_any_other_error_is_reported_and_logged(home: Path) -> None:
    assert serve.run(home, server_factory=Server(RuntimeError("no memory"))) == serve.EXIT_FAILED
    assert "service.err.log" in _failure(home)
    assert "no memory" in (home / "data" / "service.err.log").read_text(encoding="utf-8")


def test_a_restart_waits_for_the_old_service_to_leave_the_port(home: Path, monkeypatch) -> None:
    waited = []
    monkeypatch.setattr(serve, "wait_until", lambda check, seconds: waited.append(seconds) or check())
    serve.run(home, wait_for_port=True, server_factory=Server())
    serve.run(home, server_factory=Server())
    assert waited == [serve.PORT_WAIT_S, serve.HOLD_WAIT_S, serve.HOLD_WAIT_S]


def test_the_environment_carries_the_choices_to_child_processes(home: Path) -> None:
    given: dict[str, str] = {}
    vault = home / "vault"
    settings = serve.prepare_environment(
        LaunchSettings(data_dir=home / "data", vault_path=vault, port=7790), given)
    assert given["SPYGLASS_DATA_DIR"] == str(home / "data") and given["SPYGLASS_PORT"] == "7790"
    assert given["SPYGLASS_VAULT_PATH"] == str(vault) and settings.vault_path == vault
    assert Path.cwd() == (home / "data").resolve()
    if sys.platform == "win32":
        assert settings.browser_channel == serve.WINDOWS_BROWSER


def test_a_long_log_is_moved_aside(tmp_path: Path) -> None:
    (tmp_path / "service.log").write_text("x" * 50, encoding="utf-8")
    serve.redirect_output(tmp_path, limit_bytes=10)
    print("fresh")
    assert (tmp_path / "service.log.1").read_text(encoding="utf-8") == "x" * 50
    assert (tmp_path / "service.log").read_text(encoding="utf-8") == "fresh\n"


def test_a_log_that_cannot_be_opened_does_not_stop_the_start(tmp_path: Path) -> None:
    (tmp_path / "service.log").mkdir()
    serve.redirect_output(tmp_path)
    print("goes nowhere")


def test_a_stuck_stop_ends_the_process(monkeypatch) -> None:
    ended = []
    monkeypatch.setattr(serve, "STOP_LIMIT_S", 0.0)
    serve._end_if_stuck(ended.append)
    from spyglass_service.launch.health import wait_until

    assert wait_until(lambda: ended == [0], 5)


def test_the_logs_are_written_out_before_the_end(monkeypatch) -> None:
    class Broken(io.StringIO):
        def flush(self) -> None:
            raise OSError("gone")

    ended = []
    monkeypatch.setattr(sys, "stdout", Broken())
    monkeypatch.setattr(sys, "stderr", None)
    serve.end_process(3, ended.append)
    assert ended == [3]
    monkeypatch.undo()


def test_the_command_line_names_the_home_folder(monkeypatch, tmp_path: Path) -> None:
    seen = []
    monkeypatch.setattr(serve, "run", lambda home, *, wait_for_port: seen.append((home, wait_for_port)) or 0)
    assert serve.main(["--home", str(tmp_path), "--wait-for-port"]) == 0
    assert serve.main(["--home", str(tmp_path)]) == 0
    assert seen == [(tmp_path, True), (tmp_path, False)]


def test_the_real_service_says_the_plugin_started_it(home: Path) -> None:
    server = serve._service(Settings(_env_file=None, data_dir=home / "data", port=7790), lambda: None)
    app = server.config.app
    try:
        assert app.state.started_by == "plugin"
    finally:
        app.state.engine.dispose()
