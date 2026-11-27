"""Where the program of a subscription engine is: the path the reader gave, or the one found.

Claude Code, Antigravity and Codex run a program that is already on the reader's computer. Spyglass
looks for it by itself; when that fails, the reader gives the path on the Settings page. The path
is a program Spyglass will run, so it is only ever set by the reader there (no assistant has an
action for these settings), it must be a full path to a file that exists, and the file must carry
the name of the program. It is stored beside the other settings, in the one place every run of
that program already reads.
"""

import sys
from dataclasses import dataclass
from pathlib import Path

from spyglass_service.config import Settings, save_overlay


@dataclass(frozen=True)
class Program:
    """One program that takes a path: the setting that stores it, its name and its file names."""

    setting: str
    name: str
    files: tuple[str, ...]


# The file names a path may end in, the Windows ones first.
PROGRAMS: dict[str, Program] = {
    "claude_code": Program("claude_command", "Claude Code", ("claude.exe", "claude.cmd", "claude")),
    "antigravity": Program("agy_command", "Antigravity", ("agy.exe", "agy.cmd", "agy")),
    "codex_cli": Program("codex_command", "Codex CLI", ("codex.exe", "codex.cmd", "codex")),
}


class PathRefused(ValueError):
    """A path that cannot be used; the message is safe to show the reader."""


def takes_path(engine_id: str) -> bool:
    """Whether this engine runs a program whose path the reader may give."""
    return engine_id in PROGRAMS


def file_name(engine_id: str) -> str:
    """The file name the reader is asked for on this system, such as "claude.exe"."""
    files = PROGRAMS[engine_id].files
    return files[0] if sys.platform == "win32" else files[-1]


def checked(engine_id: str, text: str) -> str | None:
    """The path as it will be stored, or None for an empty box (back to the automatic search).

    Raises PathRefused when the text is not a full path, the file does not carry the name of
    the program, or no file is there.
    """
    cleaned = text.strip().strip('"').strip()
    if not cleaned:
        return None
    program = PROGRAMS[engine_id]
    if cleaned.startswith(("\\\\", "//")):
        # A share on the network is another computer's program, and whoever controls that share
        # controls what runs here.
        raise PathRefused(f"Give the path to {file_name(engine_id)} on this computer, not on a "
                          "network share.")
    path = Path(cleaned)
    if not path.is_absolute():
        raise PathRefused(f"Give the full path to {file_name(engine_id)}, starting from the drive "
                          "or the top folder.")
    if path.name.lower() not in program.files:
        raise PathRefused(f"The file must be named {file_name(engine_id)}. Spyglass runs this "
                          f"program, so it accepts only {program.name} itself.")
    if not path.is_file():
        raise PathRefused("No file was found at that path.")
    return str(path)


def store(settings: Settings, engine_id: str, path: str | None) -> None:
    """Keep the path (or its absence) in the settings file and in the running settings."""
    key = PROGRAMS[engine_id].setting
    save_overlay(settings, {key: path})
    setattr(settings, key, path)


def describe(settings: Settings, engine_id: str, found: str | None) -> dict | None:
    """What the engine's row shows: the path in use, the path the reader gave, and the file name.

    `found` is the program the engine would run now; it is None when a path the reader gave no
    longer holds a file, and `stored` then still says which path that was, so the row can show
    it and the reader can empty it. None for an engine that takes no path.
    """
    if not takes_path(engine_id):
        return None
    stored = getattr(settings, PROGRAMS[engine_id].setting, None)
    return {"path": found, "given": bool(stored), "stored": str(stored) if stored else None,
            "file": file_name(engine_id)}
