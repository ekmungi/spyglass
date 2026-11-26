"""The file part of a reset: the files and folders of the data folder that hold the reader's data.

It runs only after the database part has committed. A file that cannot be removed (another program
holds it open, say) is reported in a plain sentence and never stops the rest.
"""

import logging
import shutil
from pathlib import Path

from spyglass_service.radar.data_reset.plan import (
    ATTACHMENTS_COUNTER,
    ATTACHMENTS_FOLDER,
    DATA_FILES,
    DATA_FOLDERS,
    PREFERENCES_FILE,
    SETTINGS_FILE,
)

logger = logging.getLogger(__name__)


def _problem(name: str, error: OSError) -> str:
    """One plain sentence for something that could not be removed."""
    return f"{name} could not be removed ({error.strerror or type(error).__name__}); delete it by hand if you want it gone."


def _remove_file(path: Path, problems: list[str]) -> None:
    """Delete one file when it exists."""
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        logger.warning("could not remove %s: %s", path.name, error)
        problems.append(_problem(path.name, error))


def _remove_folder(path: Path, problems: list[str], label: str | None = None) -> None:
    """Delete one folder with everything in it when it exists."""
    if not path.exists():
        return
    try:
        shutil.rmtree(path)
    except OSError as error:
        logger.warning("could not remove the folder %s: %s", path.name, error)
        problems.append(_problem(label or path.name, error))


def _remove_attachments(data_dir: Path, problems: list[str]) -> None:
    """Delete every conversation's folder of attached files but keep the counter of ids handed out."""
    root = data_dir / ATTACHMENTS_FOLDER
    if not root.is_dir():
        return
    for child in root.iterdir():
        if child.name == ATTACHMENTS_COUNTER:
            continue
        if child.is_dir():
            _remove_folder(child, problems, f"{ATTACHMENTS_FOLDER}/{child.name}")
        else:
            _remove_file(child, problems)


def remove_files(data_dir: Path, scope: str, *, default_preferences_note: bool) -> list[str]:
    """Remove the files of `scope` from the data folder; returns one sentence for each that stayed.

    Args:
        data_dir: The data folder. Backups, the downloaded model, the lock files, the version file and
            the key of the Send to Spyglass button are never touched.
        scope: "data" or "everything"; only "everything" removes the saved settings file.
        default_preferences_note: True when the learned-preferences note is the copy in the data
            folder (a note the reader pointed into a vault is never removed).
    """
    problems: list[str] = []
    for name in DATA_FILES:
        _remove_file(data_dir / name, problems)
    if default_preferences_note:
        _remove_file(data_dir / PREFERENCES_FILE, problems)
    for name in DATA_FOLDERS:
        _remove_folder(data_dir / name, problems)
    _remove_attachments(data_dir, problems)
    if scope == "everything":
        _remove_file(data_dir / SETTINGS_FILE, problems)
    return problems
