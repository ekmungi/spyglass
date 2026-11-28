"""Tests for the "Open file" window the Settings page asks the service to show for Browse."""

import subprocess
import sys

import pytest

from spyglass_service.desktop import file_window


def test_the_window_is_offered_on_windows_only(monkeypatch):
    monkeypatch.setattr(file_window.sys, "platform", "linux")
    with pytest.raises(file_window.NoFileWindow):
        file_window.pick_file("Choose", ("agy.exe",))


def test_the_chosen_path_comes_back_and_a_closed_window_gives_none(monkeypatch):
    monkeypatch.setattr(file_window.sys, "platform", "win32")
    seen: dict = {}

    def run(args, **kwargs):
        seen.update(args=args, env=kwargs["env"], timeout=kwargs["timeout"])
        return subprocess.CompletedProcess(args, 0, stdout="C:\\Tools\\agy\\agy.exe\r\n".encode(), stderr=b"")

    assert file_window.pick_file("Where is Antigravity?", ("agy.exe", "agy.cmd"), run=run) == "C:\\Tools\\agy\\agy.exe"
    # The words travel in the environment, never inside the command text.
    assert seen["env"]["SPYGLASS_PICK_TITLE"] == "Where is Antigravity?"
    assert seen["env"]["SPYGLASS_PICK_FILTER"] == "agy.exe; agy.cmd|agy.exe;agy.cmd"
    assert "Antigravity" not in " ".join(seen["args"]) and seen["timeout"] == file_window.WAIT_SECONDS
    closed = lambda args, **kw: subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b"")  # noqa: E731
    assert file_window.pick_file("Choose", ("agy.exe",), run=closed) is None


def test_a_window_that_cannot_open_or_is_left_open_is_reported(monkeypatch):
    monkeypatch.setattr(file_window.sys, "platform", "win32")

    def broken(args, **kwargs):
        return subprocess.CompletedProcess(args, 1, stdout=b"", stderr=b"boom")

    def slow(args, **kwargs):
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    for run in (broken, slow):
        with pytest.raises(file_window.NoFileWindow):
            file_window.pick_file("Choose", ("agy.exe",), run=run)


def test_only_one_window_at_a_time(monkeypatch):
    monkeypatch.setattr(file_window.sys, "platform", "win32")

    def run(args, **kwargs):
        with pytest.raises(file_window.WindowAlreadyOpen):
            file_window.pick_file("Second", ("agy.exe",), run=run)
        return subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b"")

    assert file_window.pick_file("First", ("agy.exe",), run=run) is None


@pytest.mark.skipif(sys.platform != "win32", reason="the window is a Windows part")
def test_the_part_of_the_script_before_the_window_is_valid_powershell():
    done = subprocess.run([file_window.powershell(), "-NoProfile", "-NonInteractive", "-STA", "-Command",
                           file_window.PREPARE + "; 'ready'"], capture_output=True, timeout=60,
                          env={**file_window.os.environ, "SPYGLASS_PICK_TITLE": "t",
                               "SPYGLASS_PICK_FILTER": "agy.exe|agy.exe"})
    assert done.returncode == 0 and done.stdout.decode().strip() == "ready", done.stderr.decode()


def test_the_folder_window_hands_back_the_chosen_folder(monkeypatch):
    monkeypatch.setattr(file_window.sys, "platform", "win32")
    seen: dict = {}

    def run(args, **kwargs):
        seen.update(args=args, env=kwargs["env"])
        return subprocess.CompletedProcess(args, 0, stdout="C:/Notes/Projects".encode(), stderr=b"")

    assert file_window.pick_folder("Choose the folder that holds your projects", run=run) == "C:/Notes/Projects"
    assert seen["env"]["SPYGLASS_PICK_TITLE"] == "Choose the folder that holds your projects"
    assert "FolderBrowserDialog" in seen["args"][-1] and "your projects" not in seen["args"][-1]
    closed = lambda args, **kw: subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b"")  # noqa: E731
    assert file_window.pick_folder("Choose", run=closed) is None


def test_the_folder_window_is_offered_on_windows_only(monkeypatch):
    monkeypatch.setattr(file_window.sys, "platform", "linux")
    with pytest.raises(file_window.NoFileWindow):
        file_window.pick_folder("Choose")
