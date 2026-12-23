"""Opening, updating and stopping Spyglass, with a pretended service and installation."""

import json
from pathlib import Path

import pytest

from spyglass_service.launch import starter as starter_mod
from spyglass_service.launch.health import NOT_SPYGLASS, Health
from spyglass_service.launch.hold import take_hold
from spyglass_service.launch.program import Program
from spyglass_service.launch.settings_file import LaunchSettings, save_settings
from spyglass_service.launch.starter import (
    FAILED,
    FAILURE_NAME,
    INSTALLING,
    INSTANCE_FILE,
    RUNNING,
    SETUP_LOCK,
    STARTING,
    STOPPED,
    Starter,
)

NOW = "0.84.0"


class World:
    """What answers on the port, and what was started or asked to stop."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.service: object = None
        self.started: list[list[str]] = []
        self.stopped = 0
        self.obeys = True
        self.independent = True
        self.fails_with = ""

    def probe(self, port: int):
        return self.service

    def ask_stop(self, port: int) -> None:
        self.stopped += 1
        if self.obeys:
            self.service = None

    def start(self, args, folder) -> bool:
        self.started.append(list(args))
        if "spyglass_service.machine.serve" in args:
            if self.fails_with:
                (self.home / FAILURE_NAME).write_text(json.dumps({"message": self.fails_with}))
            else:
                self.service = Health(NOW, "plugin")
        return self.independent


@pytest.fixture
def world(tmp_path: Path) -> World:
    save_settings(LaunchSettings(data_dir=tmp_path / "data", port=7790), tmp_path / "config.json")
    return World(tmp_path)


@pytest.fixture(autouse=True)
def _short_waits(monkeypatch) -> None:
    """No test waits for something that will not happen."""
    for name in ("ANSWER_WAIT_S", "STOP_WAIT_S", "SETUP_LOCK_WAIT_S"):
        monkeypatch.setattr(starter_mod, name, 0.0)
    # The pretended Python cannot run, which the start would take for a damaged installation.
    monkeypatch.setattr(Program, "works", lambda self: True)


@pytest.fixture
def starter(world: World) -> Starter:
    return Starter(world.home, NOW, source=Path("plugin"), probe=world.probe,
                   ask_stop=world.ask_stop, start=world.start, uv=lambda: Path("uv"))


def _installed(starter: Starter) -> None:
    """Pretend that the packages of this version are there."""
    starter.program.python().parent.mkdir(parents=True)
    starter.program.python().write_text("")
    (starter.program.folder / "ready.json").write_text("{}")


@pytest.mark.parametrize("version", [NOW, "0.85.0", "1.0.0"])
def test_a_running_spyglass_of_this_version_or_newer_is_used(starter, world, version: str) -> None:
    world.service = Health(version, "plugin")
    outcome = starter.ensure_running()
    assert outcome.usable and outcome.url == "http://127.0.0.1:7790/" and version in outcome.message
    assert world.started == [] and world.stopped == 0


def test_an_installed_spyglass_is_started(starter, world) -> None:
    _installed(starter)
    outcome = starter.ensure_running(wait_s=0)
    assert outcome.state == RUNNING
    assert world.started == [[str(starter.program.python()), "-m", "spyglass_service.machine.serve",
                              "--home", str(world.home)]]


def test_the_first_time_the_packages_are_installed_beside_the_session(starter, world) -> None:
    outcome = starter.ensure_running()
    assert outcome.state == INSTALLING and not outcome.usable
    [args] = world.started
    assert args[1].endswith("command.py") and args[2:] == [
        "setup", "--home", str(world.home), "--uv", "uv"]


def test_an_older_spyglass_goes_on_while_the_new_one_installs(starter, world) -> None:
    world.service = Health("0.82.0", "desktop")
    outcome = starter.ensure_running()
    assert outcome.usable and "0.82.0" in outcome.message and NOW in outcome.message
    assert world.stopped == 0 and len(world.started) == 1


def test_an_older_spyglass_is_replaced_once_the_new_one_is_ready(starter, world) -> None:
    _installed(starter)
    world.service = Health("0.82.0", "desktop")
    outcome = starter.ensure_running(wait_s=0)
    assert outcome.state == RUNNING and outcome.version == NOW and world.stopped == 1


def test_an_older_spyglass_that_does_not_stop_is_left_alone(starter, world) -> None:
    _installed(starter)
    world.service, world.obeys = Health("0.82.0", "desktop"), False
    outcome = starter.ensure_running(wait_s=0)
    assert outcome.state == FAILED and "did not stop" in outcome.message and world.started == []


def test_a_developers_spyglass_is_never_replaced(starter, world) -> None:
    _installed(starter)
    world.service = Health("0.1.0", "developer")
    assert starter.ensure_running().usable and world.stopped == 0


@pytest.mark.parametrize("ask", ["ensure_running", "status", "stop"])
def test_another_program_on_the_port_is_named_and_left_alone(starter, world, ask: str) -> None:
    world.service = NOT_SPYGLASS
    outcome = getattr(starter, ask)()
    assert outcome.state == FAILED and "7790" in outcome.message
    assert world.started == [] and world.stopped == 0


def test_a_spyglass_that_answers_late_is_still_recognised(starter, world, monkeypatch) -> None:
    monkeypatch.setattr(starter_mod, "ANSWER_WAIT_S", 5.0)
    answers = iter([NOT_SPYGLASS, Health(NOW, "plugin")])
    late = Starter(world.home, NOW, probe=lambda port: next(answers), start=world.start)
    assert late.ensure_running().usable


def test_the_reason_of_a_failed_start_is_passed_on(starter, world) -> None:
    _installed(starter)
    world.fails_with = "The data folder is gone."
    assert starter.ensure_running(wait_s=0).message == "The data folder is gone."
    assert starter.status().message == "The data folder is gone."
    world.fails_with = ""
    assert starter.ensure_running(wait_s=0).usable  # the old reason is forgotten


def test_a_slow_start_says_so(starter, world) -> None:
    _installed(starter)
    slow = Starter(world.home, NOW, probe=world.probe, start=lambda args, folder: True)
    assert slow.ensure_running(wait_s=0).state == STARTING


def test_a_start_that_depends_on_the_session_says_so(starter, world) -> None:
    _installed(starter)
    world.independent = False
    assert "when this session ends" in starter.ensure_running(wait_s=0).message


def test_a_missing_uv_says_how_to_get_it(world) -> None:
    outcome = Starter(world.home, NOW, probe=world.probe, uv=lambda: None).ensure_running()
    assert outcome.state == FAILED and "docs.astral.sh/uv" in outcome.message


def test_stopping_asks_and_waits(starter, world) -> None:
    assert starter.stop().state == STOPPED and world.stopped == 0
    world.service = Health(NOW, "plugin")
    assert starter.stop().state == STOPPED and world.stopped == 1
    world.service, world.obeys = Health(NOW, "plugin"), False
    assert starter.stop().state == FAILED


def test_the_status_starts_nothing(starter, world) -> None:
    assert starter.status().state == STOPPED
    world.service = Health(NOW, "plugin")
    assert starter.status().state == RUNNING
    assert world.started == []


def test_the_status_of_an_installation(starter, world) -> None:
    starter.program.write_state("running")
    # Without a process that holds the lock, the installation was cut off.
    assert starter.status().state == STOPPED
    hold = take_hold(starter.program.root / SETUP_LOCK)
    try:
        assert starter.status().state == INSTALLING
        assert starter.ensure_running().state == INSTALLING and world.started == []
    finally:
        hold.release()
    starter.program.write_state("failed", "no space left")
    assert starter.status().message == "no space left"


def test_broken_settings_are_reported(starter, world) -> None:
    (world.home / "config.json").write_text("{")
    for ask in (starter.ensure_running, starter.stop, starter.status):
        assert ask().state == FAILED and "config.json" in ask().message


def test_the_background_work_installs_then_starts(starter, world, monkeypatch) -> None:
    def install(program, source, uv):
        _installed(starter)

    monkeypatch.setattr(starter_mod, "install", install)
    assert starter.set_up_and_start().state == RUNNING
    assert starter.program.read_state().state == "done"


def test_a_failed_installation_is_noted(starter, world, monkeypatch) -> None:
    monkeypatch.setattr(starter_mod, "install", lambda *given: "no network")
    assert starter.set_up_and_start().message == "no network"
    assert starter.status().message == "no network" and world.started == []


def test_a_second_installation_leaves_the_work_to_the_first(starter, monkeypatch) -> None:
    monkeypatch.setattr(starter_mod, "install", lambda *given: pytest.fail("installed twice"))
    hold = take_hold(starter.program.root / SETUP_LOCK)
    try:
        assert starter.set_up_and_start().state == INSTALLING
    finally:
        hold.release()


def test_a_spyglass_that_does_not_answer_yet_is_not_called_stopped(starter, world) -> None:
    (world.home / "data").mkdir()
    assert starter.status().state == STOPPED
    assert not (world.home / "data" / INSTANCE_FILE).exists()  # asking leaves nothing behind
    hold = take_hold(world.home / "data" / INSTANCE_FILE)
    try:
        assert starter.status().state == STARTING
        assert starter.stop().state == STARTING and world.stopped == 0
    finally:
        hold.release()
    assert starter.status().state == STOPPED


def test_an_older_session_starts_the_newer_version_that_is_installed(starter, world) -> None:
    """The newer one has already changed the data, which this version could no longer open."""
    newer = Program(world.home, "0.100.0")
    newer.python().parent.mkdir(parents=True)
    newer.python().write_text("")
    (newer.folder / "ready.json").write_text("{}")
    assert starter.ensure_running(wait_s=0).state == RUNNING
    assert world.started[0][0] == str(newer.python()) and newer.is_ready()


def test_a_damaged_installation_is_made_again_at_the_next_opening(starter, world, monkeypatch) -> None:
    _installed(starter)
    monkeypatch.setattr(Program, "works", lambda self: False)
    dead = Starter(world.home, NOW, probe=world.probe, start=lambda args, folder: True,
                   uv=lambda: Path("uv"))
    outcome = dead.ensure_running(wait_s=0)
    assert outcome.state == FAILED and "damaged" in outcome.message
    assert starter.ensure_running().state == INSTALLING
