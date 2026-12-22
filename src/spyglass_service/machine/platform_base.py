"""What Spyglass needs from the operating system, and the adapter for this machine.

Windows is the sole adapter today; `default_platform` returns None elsewhere, so callers can leave
out what they cannot offer instead of failing.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class Browser:
    """An installed browser: a stable id, a display name, its executable and its extensions page."""

    id: str
    name: str
    exe: Path
    extensions_url: str


class Platform(Protocol):
    """The operating-system operations the Settings page uses."""

    def installed_browsers(self) -> list[Browser]:
        """The supported browsers that are installed on this machine."""
        ...

    def open_extensions_page(self, browser_id: str) -> None:
        """Open a browser's extensions page; raises KeyError for an unknown or missing browser."""
        ...


def no_window_flags() -> int:
    """The `creationflags` that start a console program without a console window.

    The service runs under pythonw.exe, which has no console, so Windows gives every console
    child (Claude's command line, yt-transcribe, taskkill) a window of its own unless asked not
    to. Other systems have no such windows, and subprocess refuses non-zero flags there.
    """
    if sys.platform == "win32":
        return subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
    return 0


def default_platform() -> Platform | None:
    """The adapter for this machine: a `WindowsPlatform` on Windows, None on any other system."""
    if sys.platform != "win32":
        return None
    # Imported here so that no Windows-only module loads on other systems.
    from spyglass_service.machine.platform_windows import WindowsPlatform

    return WindowsPlatform()
