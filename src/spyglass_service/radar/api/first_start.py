"""First-start API: the page a new Spyglass opens on, which asks where the data should live.

GET  /machine/first-start   whether the page is needed, and the data folder and vault in use
POST /machine/first-start   save the chosen data folder and vault; restart on another folder

Without a settings file the service starts on the default folder, and this page asks for the data
folder and an optional vault. A folder is checked first (older or newer data is refused). Choosing
another folder saves it and restarts Spyglass on it; keeping the default needs no restart. Every
route is same-origin only: a web page must not be able to move the data.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from spyglass_service import __version__
from spyglass_service.config import save_overlay
from spyglass_service.launch.independent import start_independent
from spyglass_service.launch.program import Program
from spyglass_service.launch.settings_file import (
    ConfigError,
    LaunchSettings,
    home,
    load_settings,
    save_settings,
)
from spyglass_service.machine.datadir import FolderVerdict, check_data_dir
from spyglass_service.radar.api.importer import same_origin_only
from spyglass_service.request_guards import require_json

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/machine", dependencies=[Depends(same_origin_only)])

# Longest folder path accepted; Windows' classic limit is 260 characters.
PATH_MAX = 500


class FirstStartBody(BaseModel):
    """JSON body of POST /machine/first-start."""

    data_dir: str = Field(max_length=PATH_MAX)
    vault_path: str | None = Field(default=None, max_length=PATH_MAX)


def spawn_restart() -> None:
    """Start a new Spyglass that waits for this one to free the port; this one then stops."""
    start_independent([sys.executable, "-m", "spyglass_service.machine.serve", "--home",
                       str(home()), "--wait-for-port"], home())


def _launch_settings(request: Request) -> LaunchSettings | None:
    """The settings the plugin starts Spyglass with; None for a developer's run, which has none,
    and when the file is broken."""
    if getattr(request.app.state, "started_by", "developer") != "plugin":
        return None
    try:
        return load_settings()
    except ConfigError:
        return None


def _same_folder(first: Path, second: Path) -> bool:
    """Whether two paths name the same folder, ignoring case and a trailing separator."""
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(os.path.abspath(second))


def _inside(path: Path, folder: Path) -> bool:
    """Whether `path` is `folder` or lies under it."""
    inner, outer = (os.path.normcase(os.path.abspath(p)) for p in (path, folder))
    return inner == outer or inner.startswith(outer.rstrip("\\/") + os.sep)


def _refuse(message: str) -> HTTPException:
    """A 400 whose detail the page shows as it is."""
    return HTTPException(status_code=400, detail=message)


def _checked_folder(text: str) -> Path:
    """The chosen data folder, created if missing, after the usual checks; 400 with the reason."""
    text = text.strip()
    folder = Path(text)
    if not text or not folder.is_absolute():
        raise _refuse("Give the full path of a folder, such as D:\\Spyglass data.")
    program = Program(home(), __version__).root
    if _inside(folder, program):
        raise _refuse(f"Choose a data folder outside the program folder {program}, which an "
                      "update empties.")
    verdict, message = check_data_dir(folder, __version__, must_exist=False)
    if verdict is not FolderVerdict.OK:
        raise _refuse(message)
    if folder.exists() and not folder.is_dir():
        raise _refuse(f"{folder} is a file, not a folder.")
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise _refuse(f"Spyglass cannot create the folder {folder}: {exc.strerror or exc}") from None
    return folder


def _checked_vault(text: str | None) -> Path | None:
    """The chosen vault, which must be an existing folder, or None when none was given."""
    if text is None or not text.strip():
        return None
    vault = Path(text.strip())
    if not vault.is_absolute() or not vault.is_dir():
        raise _refuse(f"The vault folder {vault} does not exist. Choose your vault folder, or "
                      "leave it empty and set it later in Settings.")
    return vault


@router.get("/first-start")
def get_first_start(request: Request) -> dict:
    """Whether the first-start page is needed, and the folder and vault in use."""
    settings = request.app.state.settings
    config = _launch_settings(request)
    return {
        "needed": config is not None and config.first_start,
        "data_dir": str(settings.data_dir),
        "vault_path": str(settings.vault_path) if settings.vault_path else None,
    }


@router.post("/first-start", dependencies=[Depends(require_json)])
def post_first_start(body: FirstStartBody, request: Request) -> dict:
    """Save the data folder and vault; restart Spyglass on another folder.

    409 when the folder was already chosen, 400 (with the reason) for a refused folder or vault.
    """
    config = _launch_settings(request)
    if config is None or not config.first_start:
        raise HTTPException(status_code=409, detail="The data folder was already chosen.")
    folder = _checked_folder(body.data_dir)
    vault = _checked_vault(body.vault_path)
    save_settings(LaunchSettings(data_dir=folder, vault_path=vault, port=config.port))
    settings = request.app.state.settings
    restart = not _same_folder(folder, Path(settings.data_dir))
    if not restart:
        if vault is not None:
            # As when the vault is saved in Settings: it applies now and after every start.
            save_overlay(settings, {"vault_path": str(vault)})
            settings.vault_path = vault
        return {"restart": False, "data_dir": str(folder)}
    try:
        getattr(request.app.state, "restart_spawner", spawn_restart)()
    except OSError:
        logger.exception("Could not start Spyglass again on %s", folder)
        raise HTTPException(status_code=503, detail=(
            "The folder is saved, but Spyglass could not restart itself. Stop it from Claude "
            "Code or Codex and open it again.")) from None
    stop = getattr(request.app.state, "shutdown_handler", None)
    if stop is not None:
        stop()
    return {"restart": True, "data_dir": str(folder)}
