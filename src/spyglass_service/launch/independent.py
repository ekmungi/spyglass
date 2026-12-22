"""Starting a program that keeps running after the session that asked for it has ended.

A session ends the programs its plugins started. On Windows, Claude Code ends the whole process
tree, and Codex puts the plugin's helper in a job (a group of processes that Windows ends
together) that no child may leave. Spyglass is a service the reader goes on using, so Windows
itself is asked to start it: its management service (WMI) creates the process, which then belongs
to no session. On other systems a new process session has the same effect.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

# How long Windows may take to create a process; it normally needs less than a second.
START_TIMEOUT_S = 30
# The command line travels in environment variables, so that no part of it is ever read as code.
_LINE_VAR, _FOLDER_VAR = "SPYGLASS_START_LINE", "SPYGLASS_START_FOLDER"
_SCRIPT = (
    "$ErrorActionPreference = 'Stop'; "
    "$made = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments "
    f"@{{ CommandLine = $env:{_LINE_VAR}; CurrentDirectory = $env:{_FOLDER_VAR} }}; "
    "exit [int]$made.ReturnValue"
)

Runner = Callable[..., subprocess.CompletedProcess]
Spawner = Callable[..., object]


def start_independent(args: Sequence[str], folder: Path, *, platform: str = sys.platform,
                      run: Runner = subprocess.run, spawn: Spawner = subprocess.Popen) -> bool:
    """Start `args` in `folder` as a program of its own and return at once.

    The program gets the user's normal environment, not this process's. Returns True when it is
    independent of this session, and False when Windows refused to start it that way (a company
    policy can forbid it), so that it runs but may end with the session. OSError when it could
    not be started at all.
    """
    if platform != "win32":
        spawn(list(args), cwd=folder, start_new_session=True, **_no_streams())
        return True
    if _start_through_windows(args, folder, run):
        return True
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    spawn(list(args), cwd=folder, creationflags=flags, close_fds=True, **_no_streams())
    return False


def open_page(url: str, *, platform: str = sys.platform,
              start: Callable[..., bool] = start_independent) -> None:
    """Open `url` in the default browser, which must also outlive the session."""
    if platform == "win32":
        start([_system_program("rundll32.exe"), "url.dll,FileProtocolHandler", url], Path.home())
        return
    import webbrowser

    webbrowser.open(url)


def _no_streams() -> dict[str, int]:
    """Popen arguments that keep the new program off this process's input and output, which
    carry the conversation with the session."""
    return {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL}


def _system_program(*parts: str) -> str:
    """The full path of a program in Windows' own folder, so that no other one is ever run."""
    return str(Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", *parts))


def _start_through_windows(args: Sequence[str], folder: Path, run: Runner) -> bool:
    """Have Windows' management service create the process; False when it did not."""
    powershell = _system_program("WindowsPowerShell", "v1.0", "powershell.exe")
    environment = {**os.environ, _LINE_VAR: subprocess.list2cmdline(args), _FOLDER_VAR: str(folder)}
    try:
        done = run([powershell, "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
                   env=environment, capture_output=True, timeout=START_TIMEOUT_S, check=False,
                   stdin=subprocess.DEVNULL,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0
