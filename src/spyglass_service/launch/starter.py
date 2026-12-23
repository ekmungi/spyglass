"""Opening, updating and stopping Spyglass, as one session asks for it.

Every function returns an `Outcome` with a sentence for the reader. Several sessions may ask at
the same moment: the service takes a lock on its data folder and the installation takes one on
the program folder, so a second one of either ends by itself.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from spyglass_service import __version__
from spyglass_service.launch.health import (
    NOT_SPYGLASS,
    Health,
    HealthResult,
    ask_to_stop,
    probe_health,
    wait_until,
)
from spyglass_service.launch.hold import FileHold, take_hold
from spyglass_service.launch.independent import start_independent
from spyglass_service.launch.program import UV_MISSING, Program, find_uv, install, version_numbers
from spyglass_service.launch.settings_file import ConfigError, LaunchSettings, home, load_settings

# The plugin's own folder: this file is <plugin>/src/spyglass_service/launch/starter.py.
PLUGIN_ROOT = Path(__file__).resolve().parents[3]
# How long opening waits for the page before it answers "still starting". Codex gives a tool
# 60 seconds in all.
START_WAIT_S = 40.0
# How long a stopping Spyglass may take; its own limit for an orderly stop is eight seconds.
STOP_WAIT_S = 20.0
# How long a program that took the connection but did not answer properly gets to do so. A Spyglass
# in the middle of heavy work can be silent for a few seconds.
ANSWER_WAIT_S = 6.0
# Where the service leaves word when it could not start, in Spyglass's home folder.
FAILURE_NAME = "last-start.json"
SETUP_LOCK = "setup.lock"
# The file whose first byte is locked while a Spyglass runs the data folder. Spyglass 0.83.1 and
# older lock the same file, so an older Spyglass and this one never open the same data together.
INSTANCE_FILE = "desktop.instance"

# How long the installation waits for the lock. A session that only looks whether one is running
# takes the lock for a moment, which must not be mistaken for another installation.
SETUP_LOCK_WAIT_S = 5.0

RUNNING, STARTING, INSTALLING, STOPPED, FAILED = (
    "running", "starting", "installing", "stopped", "failed")


@dataclass(frozen=True)
class Outcome:
    """What became of a request: the state, a sentence for the reader, and the page's address."""

    state: str
    message: str
    url: str = ""
    version: str = ""

    @property
    def usable(self) -> bool:
        """Whether the page and the tools answer now."""
        return self.state == RUNNING


class Starter:
    """Opens and stops the Spyglass of one home folder; each outside step can be replaced."""

    def __init__(self, root: Path | None = None, version: str = __version__, *,
                 source: Path = PLUGIN_ROOT,
                 probe: Callable[[int], HealthResult] = probe_health,
                 ask_stop: Callable[[int], None] = ask_to_stop,
                 start: Callable[..., bool] = start_independent,
                 uv: Callable[[], Path | None] = find_uv) -> None:
        """root: Spyglass's home folder (default: `home()`). source: the plugin's folder."""
        self.home = root or home()
        self.version = version
        self.program = Program(self.home, version)
        self._source = source
        self._probe, self._ask_stop, self._start, self._uv = probe, ask_stop, start, uv

    def ensure_running(self, wait_s: float = START_WAIT_S) -> Outcome:
        """Make sure a Spyglass of this version, or a newer one, runs; start or install as needed.

        An older one keeps running while its successor is installed, and is stopped in the
        orderly way just before the new one starts. One started from the source code is used as
        it is and never replaced. A session from before an update, whose own version is gone,
        starts the newer one that is installed: the data may already be of that version.
        """
        try:
            settings = self._settings()
        except ConfigError as exc:
            return _unusable(exc)
        port = settings.port
        found = self._ask(port)
        if found == NOT_SPYGLASS:
            return _port_in_use(port)
        if isinstance(found, Health) and not self._outdated(found):
            return self._running(port, found)
        program = self.program.newest()
        if not program.is_ready():
            return self._install_in_background(port, found)
        if isinstance(found, Health) and not self._stop_and_wait(port):
            return Outcome(FAILED, f"Spyglass {found.version} did not stop, so {self.version} "
                                   "could not take its place. Quit it, then open Spyglass again.")
        return self._start_service(program, settings, wait_s)

    def stop(self) -> Outcome:
        """Stop the running Spyglass in the orderly way."""
        try:
            settings = self._settings()
        except ConfigError as exc:
            return _unusable(exc)
        port = settings.port
        found = self._ask(port)
        if found == NOT_SPYGLASS:
            return _port_in_use(port)
        if found is None:
            return _BETWEEN if _is_held(settings) else Outcome(STOPPED, "Spyglass is not running.")
        if self._stop_and_wait(port):
            return Outcome(STOPPED, "Spyglass has stopped. It collects nothing until it is opened again.")
        return Outcome(FAILED, "Spyglass was asked to stop but still answers. Try again in a minute.")

    def status(self) -> Outcome:
        """How Spyglass stands, without starting anything."""
        try:
            settings = self._settings()
        except ConfigError as exc:
            return _unusable(exc)
        found = self._ask(settings.port)
        if isinstance(found, Health):
            return self._running(settings.port, found)
        if found == NOT_SPYGLASS:
            return _port_in_use(settings.port)
        if _is_held(settings):
            return _BETWEEN
        noted = self.program.read_state()
        if noted is not None and noted.version == self.version and not self.program.is_ready():
            if noted.state == "running" and self._setup_is_running():
                return Outcome(INSTALLING, "Spyglass is installing its Python packages.")
            if noted.state == "failed":
                return Outcome(FAILED, noted.message)
        failure = self._read_failure()
        return Outcome(FAILED, failure) if failure else Outcome(STOPPED, "Spyglass is not running.")

    def set_up_and_start(self) -> Outcome:
        """Install the packages, then start the service: the work of the background process."""
        held: list[FileHold] = []

        def take() -> bool:
            hold = take_hold(self.program.root / SETUP_LOCK)
            held.extend([hold] if hold is not None else [])
            return bool(held)

        if not wait_until(take, SETUP_LOCK_WAIT_S):
            return Outcome(INSTALLING, "Another session is already installing Spyglass.")
        try:
            if not self.program.is_ready():
                self.program.write_state("running")
                uv = self._uv()
                problem = UV_MISSING if uv is None else install(self.program, self._source, uv)
                self.program.write_state("failed" if problem else "done", problem or "")
                if problem:
                    return Outcome(FAILED, problem)
        finally:
            held[0].release()
        return self.ensure_running()

    def _settings(self) -> LaunchSettings:
        """The settings of this home folder; ConfigError when they cannot be used."""
        return load_settings(self.home / "config.json")

    def _ask(self, port: int) -> HealthResult:
        """Who answers on the port, with a little patience for one that is slow to answer."""
        answers: list[HealthResult] = []

        def settled() -> bool:
            answers.append(self._probe(port))
            return answers[-1] != NOT_SPYGLASS

        wait_until(settled, ANSWER_WAIT_S)
        return answers[-1]

    def _outdated(self, found: Health) -> bool:
        """Whether the running Spyglass must give way to this version."""
        return (found.started_by != "developer"
                and version_numbers(found.version) < version_numbers(self.version))

    def _running(self, port: int, found: Health) -> Outcome:
        """The outcome for a Spyglass that answers."""
        url = f"http://127.0.0.1:{port}/"
        return Outcome(RUNNING, f"Spyglass {found.version} is running at {url}", url, found.version)

    def _install_in_background(self, port: int, found: HealthResult) -> Outcome:
        """Start the installation as a program of its own, unless one is already running."""
        uv = self._uv()
        if uv is None:
            return Outcome(FAILED, UV_MISSING)
        if not self._setup_is_running():
            self.program.write_state("running")
            script = self._source / "src" / "spyglass_service" / "launch" / "command.py"
            # The interpreter itself, not one from a Python environment of the session's project.
            python = getattr(sys, "_base_executable", sys.executable)
            self._start([_windowless(python), str(script), "setup", "--home", str(self.home),
                         "--uv", str(uv)], self.home)
            # From here on a question about the status finds the installation running.
            wait_until(self._setup_is_running, SETUP_LOCK_WAIT_S)
        if isinstance(found, Health):
            # The older one stays usable meanwhile; the installation replaces it at its end.
            running = self._running(port, found)
            return replace(running, message=f"{running.message} Version {self.version} is being "
                                            "installed and takes over when it is ready.")
        return Outcome(INSTALLING, "Spyglass is installing its Python packages, which takes a few "
                                   "minutes the first time. Ask for its status in a minute or two.")

    def _setup_is_running(self) -> bool:
        """Whether a process holds the installation's lock right now."""
        hold = take_hold(self.program.root / SETUP_LOCK)
        if hold is None:
            return True
        hold.release()
        return False

    def _start_service(self, program: Program, settings: LaunchSettings, wait_s: float) -> Outcome:
        """Start the service of the installed `program` and wait for its page."""
        port = settings.port
        self._failure_file().unlink(missing_ok=True)
        independent = self._start(
            [str(program.python()), "-m", "spyglass_service.machine.serve",
             "--home", str(self.home)], self.home)
        wait_until(lambda: isinstance(self._probe(port), Health) or self._read_failure() != "",
                   wait_s)
        found = self._probe(port)
        if isinstance(found, Health):
            program.remove_older()
            outcome = self._running(port, found)
            if independent:
                return outcome
            return replace(outcome, message=outcome.message + " Windows did not let it start on "
                                                              "its own, so it may stop when this session ends.")
        failure = self._read_failure()
        if failure:
            return Outcome(FAILED, failure)
        if not _is_held(settings) and not program.works():
            # Not installed again at once: if the new one failed the same way, it would never end.
            program.forget()
            return Outcome(FAILED, "The installed Spyglass is damaged and cannot start. Open "
                                   "Spyglass again, and it is installed anew.")
        return Outcome(STARTING, "Spyglass is still starting. Ask for its status in a moment.")

    def _stop_and_wait(self, port: int) -> bool:
        """Ask the running Spyglass to stop and wait until its port is free."""
        try:
            self._ask_stop(port)
        except OSError:
            # It may have stopped between the two questions, which the wait below finds out.
            pass
        return wait_until(lambda: self._probe(port) is None, STOP_WAIT_S)

    def _failure_file(self) -> Path:
        """Where the service leaves word when it could not start."""
        return self.home / FAILURE_NAME

    def _read_failure(self) -> str:
        """Why the last start failed, or an empty text."""
        try:
            data = json.loads(self._failure_file().read_text(encoding="utf-8"))
            return str(data["message"])
        except (OSError, ValueError, KeyError, TypeError):
            return ""


# A Spyglass that has its data open but does not answer.
_BETWEEN = Outcome(STARTING, "Spyglass is just starting or stopping. Ask for its status in a moment.")


def _is_held(settings: LaunchSettings) -> bool:
    """Whether a Spyglass has the data folder open. Looking creates nothing."""
    lock = settings.data_dir / INSTANCE_FILE
    try:
        if not lock.is_file():
            return False
        hold = take_hold(lock)
    except OSError:
        return False  # a folder that cannot be used; the start reports it
    if hold is None:
        return True
    hold.release()
    return False


def _unusable(problem: ConfigError) -> Outcome:
    """The outcome when the settings file cannot be used."""
    return Outcome(FAILED, f"Spyglass cannot use its settings. {problem}")


def _port_in_use(port: int) -> Outcome:
    """The outcome when something else, or a Spyglass that hangs, sits on the port."""
    return Outcome(FAILED, f"Port {port} is in use by another program, or by a Spyglass that does "
                           "not answer. Close it, then open Spyglass again.")


def _windowless(python: str) -> str:
    """The Python without a console window beside `python` on Windows; elsewhere `python`."""
    quiet = Path(python).with_name("pythonw.exe")
    return str(quiet) if sys.platform == "win32" and quiet.is_file() else python
