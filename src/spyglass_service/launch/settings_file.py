"""The settings file `config.json`: where the data lives, an optional vault, and the port.

It sits in Spyglass's home folder, `~/.spyglass`, and not in the system's application folder:
the Claude desktop app shows the programs it starts a private copy of that folder, so a session
in the app and one in a terminal would not see the same settings.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PORT = 7777
# The TCP ports a service can listen on.
MIN_PORT, MAX_PORT = 1, 65535
CONFIG_NAME = "config.json"
# Names another home folder, so that a test run never touches the real settings, data or program.
HOME_VAR = "SPYGLASS_HOME"


class ConfigError(ValueError):
    """The settings file exists but cannot be used."""


@dataclass(frozen=True)
class LaunchSettings:
    """Where the data lives, an optional vault, and the port.

    first_start is True while no data folder has been chosen: Spyglass then runs on the default
    folder, and its first page asks where the data should live.
    """

    data_dir: Path
    vault_path: Path | None = None
    port: int = DEFAULT_PORT
    first_start: bool = False


def home() -> Path:
    """Spyglass's home folder: `~/.spyglass`, or the folder that SPYGLASS_HOME names."""
    override = os.environ.get(HOME_VAR)
    return Path(override) if override else Path.home() / ".spyglass"


def config_path() -> Path:
    """Where the settings file lives."""
    return home() / CONFIG_NAME


def default_data_dir(config_file: Path) -> Path:
    """The data folder used until the reader chooses one: `data` beside the settings file."""
    return config_file.parent / "data"


def former_config_path() -> Path | None:
    """The settings file of Spyglass 0.83.1 and older on Windows; None where there cannot be one.

    None also under SPYGLASS_HOME, so that a test run never picks up a real data folder.
    """
    local = os.environ.get("LOCALAPPDATA")
    if not local or os.environ.get(HOME_VAR):
        return None
    return Path(local) / "Spyglass" / "desktop.json"


def load_settings(path: Path | None = None, former: Path | None = None) -> LaunchSettings:
    """Read the settings, taking over those of an older Spyglass when there are none yet.

    path: the settings file (default: `config_path()`). former: the older version's file
    (default: `former_config_path()`). Without either file, a first start on the default folder.
    Raises ConfigError when the file that decides cannot be used.
    """
    target = path or config_path()
    found = _read(target)
    if found is not None:
        return found
    older_file = former or former_config_path()
    older = _read(older_file) if older_file is not None else None
    if older is None:
        return LaunchSettings(data_dir=default_data_dir(target), first_start=True)
    if older.first_start:
        # The older version kept unnamed data beside its settings file. Without a database there,
        # nothing would be lost, so this counts as a new start.
        beside = older_file.parent / "data"
        if not (beside / "spyglass.db").exists():
            older = LaunchSettings(data_dir=default_data_dir(target), port=older.port,
                                   first_start=True)
        else:
            older = LaunchSettings(data_dir=beside, vault_path=older.vault_path, port=older.port)
    save_settings(older, target)
    return older


def save_settings(settings: LaunchSettings, path: Path | None = None) -> None:
    """Write the settings file as UTF-8 JSON, creating its folder.

    A data folder nobody has chosen yet is written as null, so the first page still asks for it.
    """
    target = path or config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "data_dir": None if settings.first_start else str(settings.data_dir),
        "vault_path": str(settings.vault_path) if settings.vault_path else None,
        "port": settings.port,
    }
    # Written beside the old file and then renamed, so no session ever reads half a file.
    partial = target.with_name(target.name + ".new")
    partial.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(partial, target)


def _read(path: Path) -> LaunchSettings | None:
    """The settings in `path`; None when the file is missing, ConfigError when it is unusable."""
    try:
        # utf-8-sig also reads the mark that Windows PowerShell 5.1 puts before UTF-8 text.
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ConfigError(f"Cannot read {path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"{path} must be saved as UTF-8 ({exc.reason})") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must hold a JSON object")
    data_dir, vault = data.get("data_dir"), data.get("vault_path")
    for name, value in (("data_dir", data_dir), ("vault_path", vault)):
        if value is not None and not isinstance(value, str):
            raise ConfigError(f"{path}: {name} must be text or null")
    port = data.get("port", DEFAULT_PORT)
    # A JSON true is a number to Python and must not pass as port 1. Port 0 would make the
    # service listen on a random port while the page opens port 0.
    if not isinstance(port, int) or isinstance(port, bool) or not MIN_PORT <= port <= MAX_PORT:
        raise ConfigError(f"{path}: port must be a number from {MIN_PORT} to {MAX_PORT}")
    return LaunchSettings(data_dir=Path(data_dir) if data_dir else default_data_dir(path),
                          vault_path=Path(vault) if vault else None, port=port,
                          first_start=not data_dir)
