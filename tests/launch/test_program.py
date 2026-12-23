"""Installing one version's Python environment with uv; no test runs the real uv."""

import subprocess
import tomllib
from pathlib import Path

import pytest

from spyglass_service.launch import program as program_mod
from spyglass_service.launch.program import (
    Program,
    SetupState,
    find_uv,
    install,
    version_numbers,
)


@pytest.fixture
def program(tmp_path: Path) -> Program:
    """Version 0.84.0 in an empty home folder."""
    return Program(tmp_path / "home", "0.84.0")


def _package_name() -> str:
    """The name of Spyglass's own package in pyproject.toml."""
    file = Path(__file__).resolve().parents[2] / "pyproject.toml"
    return tomllib.loads(file.read_text(encoding="utf-8"))["project"]["name"]


def _uv(program: Program, code: int = 0, output: str = "", makes_python: bool = True):
    """A stand-in for running uv; it records its calls in `seen`."""

    def run(command, **options):
        run.seen.append((command, options))
        options["stdout"].write(output)
        if makes_python:
            program.python().parent.mkdir(parents=True, exist_ok=True)
            program.python().write_text("python")
        return subprocess.CompletedProcess(command, code)

    run.seen = []
    return run


def test_a_complete_installation_is_ready(program: Program, tmp_path: Path) -> None:
    run = _uv(program)
    assert program.is_ready() is False
    assert install(program, tmp_path / "plugin", Path("uv"), run) is None
    assert program.is_ready() is True
    [(command, options)] = run.seen
    # Exactly what the lock file names, copied in, with nothing left pointing at the plugin.
    assert {"--frozen", "--no-dev", "--no-editable"} <= set(command)
    assert command[command.index("--project") + 1] == str(tmp_path / "plugin")
    # Built from the plugin's folder, never taken from an earlier build of the same version.
    assert command[command.index("--refresh-package") + 1] == _package_name()
    assert options["env"]["UV_PROJECT_ENVIRONMENT"] == str(program.folder)


def test_the_surrounding_python_environment_is_left_out(program: Program, monkeypatch) -> None:
    monkeypatch.setenv("VIRTUAL_ENV", "C:/other")
    monkeypatch.setenv("PYTHONPATH", "C:/other")
    run = _uv(program)
    install(program, Path("plugin"), Path("uv"), run)
    assert not {"VIRTUAL_ENV", "PYTHONPATH"} & set(run.seen[0][1]["env"])


def test_a_failure_shows_the_end_of_the_log_and_is_not_ready(program: Program) -> None:
    run = _uv(program, code=2, output="\n".join(f"line {n}" for n in range(20)))
    problem = install(program, Path("plugin"), Path("uv"), run)
    assert problem is not None and "line 19" in problem and "line 3\n" not in problem
    assert program.is_ready() is False


def test_an_installation_without_python_is_a_failure(program: Program) -> None:
    problem = install(program, Path("plugin"), Path("uv"), _uv(program, makes_python=False))
    assert problem is not None and "left no Python" in problem


def test_a_uv_that_cannot_be_started_is_a_failure(program: Program) -> None:
    def refused(command, **options):
        raise PermissionError("blocked")

    assert "blocked" in (install(program, Path("plugin"), Path("uv"), refused) or "")


def test_a_folder_left_by_a_broken_installation_is_replaced(program: Program) -> None:
    left = program.folder / "Lib" / "half.py"
    left.parent.mkdir(parents=True)
    left.write_text("half")
    assert install(program, Path("plugin"), Path("uv"), _uv(program)) is None
    assert not left.exists()


def test_the_state_is_read_back_and_a_damaged_note_is_none(program: Program) -> None:
    assert program.read_state() is None
    program.write_state("failed", "no space")
    assert program.read_state() == SetupState("0.84.0", "failed", "no space")
    (program.root / "setup.json").write_text("[]")
    assert program.read_state() is None


def test_python_is_kept_in_spyglasss_own_folder(program: Program) -> None:
    """The Claude desktop app shows its programs a private copy of the system's application folder,
    where uv would put it. The service starts outside the app and would not find it there."""
    run = _uv(program)
    install(program, Path("plugin"), Path("uv"), run)
    env = run.seen[0][1]["env"]
    assert env["UV_PYTHON_INSTALL_DIR"] == str(program.home / "python")
    assert env["UV_PYTHON_PREFERENCE"] == "only-managed"


def _pretend(home: Path, version: str, ready: bool = True) -> Program:
    """An installation of `version`; without `ready`, one that is still being made."""
    made = Program(home, version)
    made.python().parent.mkdir(parents=True)
    made.python().write_text("python")
    if ready:
        (made.folder / "ready.json").write_text("{}")
    return made


def test_a_newer_version_is_never_removed(program: Program) -> None:
    """A session from before an update must not delete what the newer one is installing."""
    _pretend(program.home, "0.84.0")
    newer = _pretend(program.home, "0.100.0", ready=False)
    program.remove_older()
    assert newer.folder.is_dir()


def test_the_newest_complete_installation_is_found(program: Program) -> None:
    assert program.newest() == program
    _pretend(program.home, "0.83.0")
    _pretend(program.home, "0.100.0")
    _pretend(program.home, "0.101.0", ready=False)
    assert program.newest().version == "0.100.0"


def test_a_damaged_installation_is_recognised_and_forgotten(program: Program) -> None:
    _pretend(program.home, "0.84.0")

    def ends_with(code: int):
        return lambda command, **options: subprocess.CompletedProcess(command, code)

    def busy(command, **options):
        raise subprocess.TimeoutExpired(command, options["timeout"])

    assert program.works(ends_with(0)) and program.works(busy)
    assert not program.works(ends_with(1))
    assert not program.works()  # the pretended Python is no program at all
    program.forget()
    assert not program.is_ready()


def test_versions_are_compared_as_numbers() -> None:
    assert version_numbers("0.9.0") < version_numbers("0.84.0")
    assert version_numbers("odd") == ()


def test_only_the_older_versions_are_removed(program: Program) -> None:
    install(program, Path("plugin"), Path("uv"), _uv(program))
    older = program.root / "0.83.0"
    older.mkdir()
    (older / "ready.json").write_text("{}")
    program.remove_older()
    assert program.is_ready() and not older.exists() and program.log.exists()


def test_the_python_without_a_console_is_used_on_windows(program: Program) -> None:
    assert program.python("win32").name == "pythonw.exe"
    assert program.python("linux") == program.folder / "bin" / "python"


def test_uv_is_found_by_its_variable_then_the_path_then_its_home(monkeypatch, tmp_path: Path) -> None:
    named = tmp_path / "named-uv"
    named.write_text("")
    monkeypatch.setenv("UV", str(named))
    assert find_uv() == named
    monkeypatch.delenv("UV")
    monkeypatch.setattr(program_mod.shutil, "which", lambda name: "C:/tools/uv.exe")
    assert find_uv() == Path("C:/tools/uv.exe")
    monkeypatch.setattr(program_mod.shutil, "which", lambda name: None)
    monkeypatch.setattr(program_mod.Path, "home", lambda: tmp_path)
    assert find_uv() is None
    name = "uv.exe" if program_mod.sys.platform == "win32" else "uv"
    usual = tmp_path / ".local" / "bin" / name
    usual.parent.mkdir(parents=True)
    usual.write_text("")
    assert find_uv() == usual
