"""The program folder: one Python environment per version, `~/.spyglass/program/<version>`.

The service runs from there and never from the plugin's own folder, because Claude Code and Codex
replace and later delete that folder when the plugin is updated, while the service may run for
weeks. `uv` installs the packages exactly as the plugin's lock file names them.

Python itself goes into `~/.spyglass/python`. Its usual place is the system's application folder, of
which the Claude desktop app shows its programs a private copy: a service started outside the app
would not find it there.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

# The Python that every installation gets; uv downloads it when the computer has none.
PYTHON_VERSION = "3.13"
# Written last, so an installation that was cut off never counts as complete.
READY_NAME = "ready.json"
# Spyglass's own package, as pyproject.toml names it.
PACKAGE_NAME = "spyglass-service"
STATE_NAME = "setup.json"
LOG_NAME = "setup.log"
# How much of the log's end a failure message shows.
TAIL_LINES = 6
# How long the look at an installation that did not start may take. Codex gives a tool 60 seconds
# in all, and the wait for the page has used most of them.
CHECK_LIMIT_S = 12

UV_MISSING = ("Spyglass needs uv, the tool that installs its Python packages, and cannot find it. "
              "Install it from https://docs.astral.sh/uv/ (on Windows: winget install astral-sh.uv), "
              "start a new session, and open Spyglass again.")


def version_numbers(version: str) -> tuple[int, ...]:
    """'0.84.0' as (0, 84, 0); an empty tuple, which is older than anything, when it is not
    a plain version."""
    try:
        return tuple(int(part) for part in version.split("."))
    except ValueError:
        return ()


@dataclass(frozen=True)
class SetupState:
    """How the installation of the packages stands: "running", "done" or "failed"."""

    version: str
    state: str
    message: str = ""


@dataclass(frozen=True)
class Program:
    """The installation of one version in Spyglass's home folder."""

    home: Path
    version: str

    @property
    def root(self) -> Path:
        """The folder that holds the installations of all versions."""
        return self.home / "program"

    @property
    def folder(self) -> Path:
        """This version's Python environment."""
        return self.root / self.version

    @property
    def log(self) -> Path:
        """What uv wrote during the last installation."""
        return self.root / LOG_NAME

    def python(self, platform: str = sys.platform) -> Path:
        """The Python that runs the service: the one without a console window on Windows."""
        if platform == "win32":
            return self.folder / "Scripts" / "pythonw.exe"
        return self.folder / "bin" / "python"

    def is_ready(self) -> bool:
        """Whether this version was installed completely."""
        return (self.folder / READY_NAME).is_file() and self.python().exists()

    def newest(self) -> Program:
        """The newest complete installation above this version, or this one when there is none."""
        names = [entry.name for entry in self.root.iterdir()] if self.root.is_dir() else []
        newer = [Program(self.home, name) for name in names
                 if version_numbers(name) > version_numbers(self.version)]
        return max((program for program in newer if program.is_ready()),
                   key=lambda program: version_numbers(program.version), default=self)

    def works(self, run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> bool:
        """Whether the installed Python can load the service. A busy computer counts as yes."""
        try:
            return run([str(self.python()), "-c", "import spyglass_service.machine.serve"],
                       cwd=self.root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=False, timeout=CHECK_LIMIT_S,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0
        except subprocess.TimeoutExpired:
            return True
        except OSError:
            return False

    def forget(self) -> None:
        """Let this installation count as missing, so that the next opening makes it again."""
        (self.folder / READY_NAME).unlink(missing_ok=True)

    def read_state(self) -> SetupState | None:
        """How the last installation stands, or None when there was none or its note is damaged."""
        try:
            data = json.loads((self.root / STATE_NAME).read_text(encoding="utf-8"))
            return SetupState(str(data["version"]), str(data["state"]), str(data.get("message", "")))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def write_state(self, state: str, message: str = "") -> None:
        """Note how the installation stands, for the sessions that ask."""
        self.root.mkdir(parents=True, exist_ok=True)
        note = self.root / STATE_NAME
        partial = note.with_name(STATE_NAME + ".new")
        partial.write_text(json.dumps(asdict(SetupState(self.version, state, message))),
                           encoding="utf-8")
        os.replace(partial, note)

    def remove_older(self) -> None:
        """Delete the installations of older versions; one still in use is left for next time.

        A newer one stays: another session may be installing it right now.
        """
        for entry in self.root.iterdir() if self.root.is_dir() else ():
            if entry.is_dir() and version_numbers(entry.name) < version_numbers(self.version):
                # First, so that a folder deleted only in part never counts as installed.
                (entry / READY_NAME).unlink(missing_ok=True)
                shutil.rmtree(entry, ignore_errors=True)


def find_uv() -> Path | None:
    """The uv program: the one that started this process, else the one on the path, else its
    usual places. A process that Windows started may have a shorter path than the session."""
    named = os.environ.get("UV")
    if named and Path(named).is_file():
        return Path(named)
    found = shutil.which("uv")
    if found:
        return Path(found)
    name = "uv.exe" if sys.platform == "win32" else "uv"
    places = (Path.home() / ".local" / "bin" / name, Path.home() / ".cargo" / "bin" / name)
    return next((place for place in places if place.is_file()), None)


def install(program: Program, source: Path, uv: Path,
            run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> str | None:
    """Install the version in the plugin folder `source`; None on success, else what went wrong.

    `--no-editable` copies Spyglass's own code into the environment too, so nothing points back
    to the plugin's folder. `--refresh-package` builds that code from `source`; uv would otherwise
    take an earlier build of the same version from its cache. A folder left by an installation that
    was cut off is removed first.
    """
    program.root.mkdir(parents=True, exist_ok=True)
    if program.folder.exists():
        shutil.rmtree(program.folder, ignore_errors=True)
    # Variables of a surrounding Python environment or of another uv run would redirect the work.
    kept = {key: value for key, value in os.environ.items()
            if key not in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME", "UV_PROJECT", "UV_PYTHON",
                           "UV_MANAGED_PYTHON", "UV_NO_MANAGED_PYTHON")}
    command = [str(uv), "sync", "--project", str(source), "--frozen", "--no-dev", "--no-editable",
               "--python", PYTHON_VERSION, "--compile-bytecode", "--no-progress",
               "--refresh-package", PACKAGE_NAME]
    try:
        with open(program.log, "w", encoding="utf-8", errors="replace") as log:
            done = run(command, cwd=program.root, stdin=subprocess.DEVNULL, stdout=log,
                       stderr=subprocess.STDOUT, check=False,
                       env={**kept, "UV_PROJECT_ENVIRONMENT": str(program.folder),
                            "UV_PYTHON_INSTALL_DIR": str(program.home / "python"),
                            "UV_PYTHON_PREFERENCE": "only-managed",
                            "UV_PYTHON_DOWNLOADS": "automatic"},
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as exc:
        return f"The installation could not start: {exc}"
    if done.returncode != 0:
        return f"The installation of the Python packages failed. {program.log} ends with:\n{_tail(program.log)}"
    if not program.python().exists():
        return f"The installation left no Python in {program.folder}. Details are in {program.log}."
    (program.folder / READY_NAME).write_text(json.dumps({"version": program.version}),
                                             encoding="utf-8")
    return None


def _tail(log: Path) -> str:
    """The last lines of the log, or an empty text when it cannot be read."""
    try:
        return "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-TAIL_LINES:])
    except OSError:
        return ""
