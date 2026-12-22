"""The Windows adapter, driven through fake browser paths and a fake way to start a program."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from spyglass_service.machine import platform_base, platform_windows
from spyglass_service.machine.platform_base import Browser, default_platform
from spyglass_service.machine.platform_windows import WindowsPlatform


def _exe(tmp_path: Path, *parts: str) -> Path:
    """An empty file that stands for a browser's program."""
    path = tmp_path.joinpath(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    return path


def test_installed_browsers_lists_only_existing_executables(tmp_path: Path) -> None:
    chrome = _exe(tmp_path, "chrome", "chrome.exe")
    vivaldi = _exe(tmp_path, "vivaldi-user", "vivaldi.exe")
    candidates = {
        "chrome": [tmp_path / "missing" / "chrome.exe", chrome],
        "edge": [tmp_path / "missing" / "msedge.exe"],
        "vivaldi": [vivaldi],
        "brave": [],
    }
    platform = WindowsPlatform(candidates=candidates)

    browsers = platform.installed_browsers()

    assert [b.id for b in browsers] == ["chrome", "vivaldi"]
    assert browsers[0] == Browser(
        id="chrome", name="Google Chrome", exe=chrome, extensions_url="chrome://extensions"
    )
    assert browsers[1].exe == vivaldi
    assert browsers[1].extensions_url == "vivaldi://extensions"


def test_opera_is_found_where_its_own_installer_puts_it(tmp_path: Path, monkeypatch) -> None:
    """Opera installs per user under Programs, or for all users straight under Program Files."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "pf"))
    monkeypatch.delenv("ProgramFiles(x86)", raising=False)
    found = platform_windows._default_candidates()["opera"]
    assert tmp_path / "local" / "Programs" / "Opera" / "opera.exe" in found
    assert tmp_path / "pf" / "Opera" / "opera.exe" in found


def test_opera_opens_its_own_extensions_page(tmp_path: Path) -> None:
    opera = _exe(tmp_path, "opera", "opera.exe")
    platform = WindowsPlatform(candidates={"opera": [opera]})
    browsers = platform.installed_browsers()
    assert [(b.id, b.name, b.extensions_url) for b in browsers] == [
        ("opera", "Opera", "opera://extensions")]


def test_open_extensions_page_launches_the_browser_with_its_address(tmp_path: Path) -> None:
    vivaldi = _exe(tmp_path, "vivaldi", "vivaldi.exe")
    launched: list[list[str]] = []
    platform = WindowsPlatform(
        launch=lambda args: launched.append(args),
        candidates={"vivaldi": [vivaldi]},
    )

    platform.open_extensions_page("vivaldi")

    assert launched == [[str(vivaldi), "vivaldi://extensions"]]


def test_open_extensions_page_rejects_an_unknown_browser(tmp_path: Path) -> None:
    launched: list[list[str]] = []
    platform = WindowsPlatform(
        launch=lambda args: launched.append(args),
        candidates={"chrome": [tmp_path / "missing" / "chrome.exe"]},
    )

    with pytest.raises(KeyError):
        platform.open_extensions_page("netscape")
    with pytest.raises(KeyError):
        platform.open_extensions_page("chrome")  # known, but not installed
    assert launched == []


def test_default_platform_is_none_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(platform_base.sys, "platform", "linux")
    assert default_platform() is None


def test_no_window_flags_is_zero_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    """Other systems have no console windows to hide, and subprocess refuses non-zero flags."""
    monkeypatch.setattr(platform_base.sys, "platform", "linux")
    assert platform_base.no_window_flags() == 0


@pytest.mark.skipif(sys.platform != "win32", reason="the flag exists only on Windows")
def test_no_window_flags_hides_the_console_on_windows() -> None:
    """Under pythonw a console program started without this flag opens a window."""
    assert platform_base.no_window_flags() == subprocess.CREATE_NO_WINDOW


def test_the_browser_starts_without_a_console(monkeypatch, tmp_path: Path) -> None:
    """The extensions page opens through one helper that passes the no-window flag."""
    started: list[tuple[list[str], dict]] = []
    monkeypatch.setattr(platform_windows.subprocess, "Popen",
                        lambda args, **kwargs: started.append((args, kwargs)))
    edge = _exe(tmp_path, "edge", "msedge.exe")
    platform = WindowsPlatform(candidates={"edge": [edge]})
    platform.open_extensions_page("edge")
    assert started == [([str(edge), "edge://extensions"],
                        {"creationflags": platform_base.no_window_flags()})]
