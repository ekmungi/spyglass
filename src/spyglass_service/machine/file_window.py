"""The windows for choosing a file or a folder that a page asks for when the reader presses Browse.

A web page cannot read the full path of a file or folder the reader picks, so the page asks the service,
which runs on the same computer, to show the ordinary Windows window and hand the path back.
The window is shown by Windows PowerShell, which every Windows has, so the app needs no extra
part for it. Other systems have no window here: the reader types the path.
"""

import logging
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

logger = logging.getLogger(__name__)

# How long the window may stay open before the service stops waiting for it.
WAIT_SECONDS = 300
# One window at a time: a second press of Browse must not stack a second window behind the first.
_OPEN = threading.Lock()

# Everything before the window is shown. The owner form is invisible and on top, so the window
# opens in front of the browser. The title and the filter come from the environment, so no text
# is ever pasted into the command.
PREPARE = """
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.ShowInTaskbar = $false
$owner.Opacity = 0
$owner.StartPosition = 'CenterScreen'
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.Title = $env:SPYGLASS_PICK_TITLE
$dialog.Filter = $env:SPYGLASS_PICK_FILTER
$dialog.CheckFileExists = $true
$dialog.Multiselect = $false
""".strip()
SHOW = """
$owner.Show()
$owner.Activate()
if ($dialog.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) { [Console]::Out.Write($dialog.FileName) }
$owner.Dispose()
""".strip()

# The same for a folder. The description comes from the environment as well.
PREPARE_FOLDER = """
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.ShowInTaskbar = $false
$owner.Opacity = 0
$owner.StartPosition = 'CenterScreen'
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = $env:SPYGLASS_PICK_TITLE
$dialog.ShowNewFolderButton = $false
""".strip()
SHOW_FOLDER = """
$owner.Show()
$owner.Activate()
if ($dialog.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) { [Console]::Out.Write($dialog.SelectedPath) }
$owner.Dispose()
""".strip()


class NoFileWindow(RuntimeError):
    """The window cannot be shown here; the message tells the reader what to do instead."""


class WindowAlreadyOpen(RuntimeError):
    """A window to choose a file is already open."""


def powershell() -> str:
    """Windows PowerShell by its full path, so a program named powershell on PATH is never run."""
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    return str(Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")


def _show(script: str, env: dict[str, str], what: str,
          run: Callable[..., subprocess.CompletedProcess]) -> str | None:
    """Run one window script and return what the reader chose, or None when they closed it.

    `what` names the thing chosen ("file" or "folder") in the sentences for the reader. Raises
    NoFileWindow where there is no window and WindowAlreadyOpen for a second request.
    """
    if sys.platform != "win32":
        raise NoFileWindow("Browse works on Windows only. Type the path in the box.")
    if not _OPEN.acquire(blocking=False):
        raise WindowAlreadyOpen(f"The window to choose a {what} is already open.")
    try:
        try:
            done = run([powershell(), "-NoProfile", "-NonInteractive", "-STA", "-Command", script],
                       capture_output=True, timeout=WAIT_SECONDS, env={**os.environ, **env},
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise NoFileWindow(f"The window to choose a {what} was left open too long. "
                               "Press Browse again, or type the path in the box.") from None
        except OSError as exc:
            logger.warning("The %s window could not be started: %s", what, exc)
            raise NoFileWindow(f"The window to choose a {what} could not be opened. "
                               "Type the path in the box.") from None
        if done.returncode != 0:
            logger.warning("The %s window failed: %s", what, done.stderr.decode("utf-8", "replace")[:300])
            raise NoFileWindow(f"The window to choose a {what} could not be opened. "
                               "Type the path in the box.")
        return done.stdout.decode("utf-8", "replace").strip() or None
    finally:
        _OPEN.release()


def pick_file(title: str, names: tuple[str, ...],
              run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> str | None:
    """Show the "Open file" window and return the chosen path, or None when the reader closed it.

    `title` heads the window and `names` are the only file names it lists. `run` replaces the
    process launch in tests. Raises NoFileWindow where there is no window (not Windows, the
    window failed, or it was left open too long) and WindowAlreadyOpen for a second request.
    """
    env = {"SPYGLASS_PICK_TITLE": title, "SPYGLASS_PICK_FILTER": f"{'; '.join(names)}|{';'.join(names)}"}
    return _show(f"{PREPARE}\n{SHOW}", env, "file", run)


def pick_folder(title: str,
                run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> str | None:
    """Show the window for choosing a folder and return its path, or None when the reader closed it.

    `title` is the sentence above the folder tree. Raises like `pick_file`.
    """
    return _show(f"{PREPARE_FOLDER}\n{SHOW_FOLDER}", {"SPYGLASS_PICK_TITLE": title}, "folder", run)
