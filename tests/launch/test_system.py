"""The parts of the launch package that touch the system: the lock, the port and the start."""

import subprocess
import sys
from pathlib import Path, PureWindowsPath

import pytest

from spyglass_service.launch import independent
from spyglass_service.launch.health import NOT_SPYGLASS, Health, ask_to_stop, probe_health, wait_until
from spyglass_service.launch.hold import take_hold
from spyglass_service.launch.independent import open_page, start_independent

SOURCE = Path(__file__).resolve().parents[2] / "src"

_HOLDER = """
import sys, time
from pathlib import Path
from spyglass_service.launch.hold import take_hold
print("busy" if take_hold(Path(sys.argv[1])) is None else "held", flush=True)
time.sleep(60)
"""


# --- the lock ----------------------------------------------------------------------------------

def test_a_released_lock_can_be_taken_again(tmp_path: Path) -> None:
    path = tmp_path / "new" / "some.lock"
    first = take_hold(path)
    assert first is not None and take_hold(path) is None
    first.release()
    first.release()  # a second release is harmless
    again = take_hold(path)
    assert again is not None
    again.release()


def test_the_system_drops_the_lock_when_its_owner_is_killed(tmp_path: Path) -> None:
    path = tmp_path / "some.lock"
    # The interpreter itself: the one of a virtual environment is only a starter on Windows, and
    # killing it would leave the real owner of the lock alive.
    owner = subprocess.Popen([sys._base_executable, "-c", _HOLDER, str(path)],
                             stdout=subprocess.PIPE, text=True, env={**__import__("os").environ,
                                                                     "PYTHONPATH": str(SOURCE)})
    try:
        assert owner.stdout.readline().strip() == "held"
        assert take_hold(path) is None
        owner.kill()
        owner.wait(10)
        taken = []
        assert wait_until(lambda: bool(taken.append(take_hold(path)) or taken[-1]), 5)
        taken[-1].release()
    finally:
        owner.kill()
        owner.wait(10)
        owner.stdout.close()


# --- the port ----------------------------------------------------------------------------------

def test_a_spyglass_is_known_by_its_answer(web) -> None:
    web.answers["/api/health"] = (200, '{"version": "0.84.0", "started_by": "plugin"}')
    assert probe_health(web.port) == Health("0.84.0", "plugin")


@pytest.mark.parametrize("answer", [(200, "hello"), (200, "[]"), (200, '{"version": 3}'),
                                    (500, "broken"), (404, "{}")])
def test_any_other_answer_is_not_spyglass(web, answer: tuple[int, str]) -> None:
    web.answers["/api/health"] = answer
    assert probe_health(web.port) == NOT_SPYGLASS


def test_a_free_port_is_nobody(free_port: int) -> None:
    assert probe_health(free_port) is None


def test_the_request_to_stop_is_a_json_post(web) -> None:
    web.answers["/api/shutdown"] = (202, '{"status": "stopping"}')
    ask_to_stop(web.port)
    assert web.seen[-1][:2] == ("POST", "/api/shutdown")
    assert web.seen[-1][2]["Content-Type"] == "application/json"


def test_waiting_ends_with_the_check_or_the_time() -> None:
    answers = iter([False, True])
    assert wait_until(lambda: next(answers), 5) is True
    assert wait_until(lambda: False, 0) is False


# --- a start of its own -------------------------------------------------------------------------

class Calls:
    """Records what would be started, and answers with a given exit code."""

    def __init__(self, code: int = 0) -> None:
        self.code, self.run_with, self.spawned = code, [], []

    def run(self, args, **options):
        self.run_with.append((args, options))
        return subprocess.CompletedProcess(args, self.code)

    def spawn(self, args, **options):
        self.spawned.append((args, options))


def test_windows_itself_is_asked_to_start_the_program(tmp_path: Path) -> None:
    calls = Calls()
    started = start_independent(["C:/a b/python.exe", "-m", "x; calc"], tmp_path, platform="win32",
                                run=calls.run, spawn=calls.spawn)
    [(args, options)] = calls.run_with
    assert started is True and calls.spawned == []
    # The command travels as a value, never as part of the script that PowerShell reads.
    assert "calc" not in " ".join(args)
    assert options["env"]["SPYGLASS_START_LINE"] == '"C:/a b/python.exe" -m "x; calc"'
    assert options["env"]["SPYGLASS_START_FOLDER"] == str(tmp_path)


@pytest.mark.skipif(sys.platform != "win32", reason="the start flags exist only on Windows")
def test_a_refusal_falls_back_to_a_plain_start_and_says_so(tmp_path: Path) -> None:
    calls = Calls(code=2)
    assert start_independent(["program"], tmp_path, platform="win32",
                             run=calls.run, spawn=calls.spawn) is False
    [(args, options)] = calls.spawned
    assert args == ["program"] and options["stdout"] == subprocess.DEVNULL


@pytest.mark.skipif(sys.platform != "win32", reason="the start flags exist only on Windows")
def test_a_missing_powershell_falls_back_too(tmp_path: Path) -> None:
    calls = Calls()

    def missing(args, **options):
        raise FileNotFoundError(args[0])

    assert start_independent(["program"], tmp_path, platform="win32",
                             run=missing, spawn=calls.spawn) is False
    assert len(calls.spawned) == 1


def test_other_systems_give_it_a_session_of_its_own(tmp_path: Path) -> None:
    calls = Calls()
    assert start_independent(["program"], tmp_path, platform="linux",
                             run=calls.run, spawn=calls.spawn) is True
    assert calls.spawned[0][1]["start_new_session"] is True and calls.run_with == []


def test_the_page_opens_through_the_same_start_on_windows() -> None:
    started = []
    open_page("http://127.0.0.1:7777/", platform="win32",
              start=lambda args, folder: started.append(args))
    assert started[0][1:] == ["url.dll,FileProtocolHandler", "http://127.0.0.1:7777/"]
    program = PureWindowsPath(started[0][0])
    assert program.name == "rundll32.exe" and program.is_absolute()


def test_the_page_opens_in_the_default_browser_elsewhere(monkeypatch) -> None:
    import webbrowser

    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    open_page("http://127.0.0.1:7777/", platform="linux")
    assert opened == ["http://127.0.0.1:7777/"] and independent.START_TIMEOUT_S > 0
