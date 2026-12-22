"""The Windows adapter: which browsers are installed, and opening a browser's extensions page."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

from spyglass_service.machine.platform_base import Browser, no_window_flags

# (id, display name, extensions address, executable path under an Application root)
_BROWSERS: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("chrome", "Google Chrome", "chrome://extensions", ("Google", "Chrome", "Application", "chrome.exe")),
    ("edge", "Microsoft Edge", "edge://extensions", ("Microsoft", "Edge", "Application", "msedge.exe")),
    ("vivaldi", "Vivaldi", "vivaldi://extensions", ("Vivaldi", "Application", "vivaldi.exe")),
    (
        "brave",
        "Brave",
        "brave://extensions",
        ("BraveSoftware", "Brave-Browser", "Application", "brave.exe"),
    ),
    # Opera's own installer uses Programs\Opera for one user; see _EXTRA_PARTS for all users.
    ("opera", "Opera", "opera://extensions", ("Programs", "Opera", "opera.exe")),
)
# Further places under the same roots, for a browser whose installer differs by scope.
_EXTRA_PARTS: dict[str, tuple[tuple[str, ...], ...]] = {"opera": (("Opera", "opera.exe"),)}

# Per-machine (both bitnesses) and per-user install roots, in the order they are tried.
_ROOT_VARIABLES = ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")


def _default_candidates() -> dict[str, list[Path]]:
    """Where each supported browser usually lives, from the machine's Application folders."""
    roots = [Path(os.environ[var]) for var in _ROOT_VARIABLES if os.environ.get(var)]
    return {
        browser_id: [root.joinpath(*each) for each in (parts, *_EXTRA_PARTS.get(browser_id, ()))
                     for root in roots]
        for browser_id, _name, _url, parts in _BROWSERS
    }


def _start_program(args: list[str]) -> subprocess.Popen:
    """Start a program and leave it running, with no console window under pythonw."""
    return subprocess.Popen(args, creationflags=no_window_flags())  # noqa: S603 -- no shell


class WindowsPlatform:
    """The `Platform` for Windows; how a program is started and the paths are injectable."""

    def __init__(
        self,
        launch: Callable[[list[str]], object] | None = None,
        candidates: dict[str, list[Path]] | None = None,
    ) -> None:
        """Build the adapter; each argument defaults to the real thing for this machine."""
        self._launch = launch if launch is not None else _start_program
        self._candidates = candidates if candidates is not None else _default_candidates()

    def installed_browsers(self) -> list[Browser]:
        """The supported browsers whose first existing executable is found, in a fixed order."""
        found: list[Browser] = []
        for browser_id, name, url, _parts in _BROWSERS:
            exe = next((p for p in self._candidates.get(browser_id, []) if p.is_file()), None)
            if exe is not None:
                found.append(Browser(id=browser_id, name=name, exe=exe, extensions_url=url))
        return found

    def open_extensions_page(self, browser_id: str) -> None:
        """Start the browser on its extensions page; KeyError if it is unknown or not installed."""
        for browser in self.installed_browsers():
            if browser.id == browser_id:
                # The address is a separate argument, never run through a shell.
                self._launch([str(browser.exe), browser.extensions_url])
                return
        raise KeyError(browser_id)
