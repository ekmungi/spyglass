"""The check that a data folder suits this Spyglass, and the note of who last wrote it.

Before the service opens a data folder, `check_data_dir` refuses one that holds an older Spyglass
(no redesign tables) or one a newer Spyglass has used (`spyglass-data.json` names a newer version).
The check only reads: it opens the database read-only and creates nothing.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
from enum import IntEnum
from pathlib import Path

from spyglass_service.radar.models import RadarDoc

DB_NAME = "spyglass.db"
VERSION_FILE = "spyglass-data.json"


class FolderVerdict(IntEnum):
    """Result of the data folder check."""

    OK = 0
    OLDER = 3
    NEWER = 4
    MISSING = 5


def _version_tuple(version: str) -> tuple[int, ...] | None:
    """'0.41.0' -> (0, 41, 0); None when it is not dotted integers."""
    try:
        return tuple(int(part) for part in version.strip().split("."))
    except (ValueError, AttributeError):
        return None


def _recorded_version(folder: Path) -> str | None:
    """The version that last wrote this folder, or None if unrecorded or unreadable."""
    try:
        data = json.loads((folder / VERSION_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    written_by = data.get("written_by") if isinstance(data, dict) else None
    return written_by if isinstance(written_by, str) else None


def _table_exists(db: Path) -> bool | None:
    """Whether `db` holds the radar table, read without leaving any file beside it.

    immutable=1 stops SQLite creating -wal/-shm files next to a WAL database, and as_uri()
    percent-encodes the path so a folder such as "100%41 x" is read literally. Returns None
    when the file cannot be read as a database.
    """
    try:
        conn = sqlite3.connect(f"{db.absolute().as_uri()}?mode=ro&immutable=1", uri=True)
    except sqlite3.Error:
        return None
    try:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (RadarDoc.__tablename__,),
        ).fetchone()
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    return row is not None


def _has_redesign_tables(db: Path) -> bool:
    """True unless the database is readable and lacks the radar table. A file that cannot be
    opened as a database is not called old: the service's own integrity check deals with it.

    An immutable open ignores the -wal file, and after a crash the newest tables can live only
    there. When a non-empty -wal exists the database and it are read from a temporary copy,
    so the real folder stays exactly as found.
    """
    wal = db.with_name(db.name + "-wal")
    try:
        has_wal = wal.exists() and wal.stat().st_size > 0
    except OSError:
        has_wal = False
    if not has_wal:
        found = _table_exists(db)
        return True if found is None else found
    with tempfile.TemporaryDirectory(prefix="spyglass-check-") as scratch:
        copy = Path(scratch) / DB_NAME
        try:
            shutil.copy2(db, copy)
            shutil.copy2(wal, copy.with_name(copy.name + "-wal"))
        except OSError:
            return True
        # The copy sits in a folder we own, so a normal read-only open may replay its -wal.
        try:
            conn = sqlite3.connect(f"{copy.as_uri()}?mode=ro", uri=True)
            try:
                row = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                    (RadarDoc.__tablename__,),
                ).fetchone()
            finally:
                conn.close()
        except sqlite3.Error:
            return True
        return row is not None


def check_data_dir(path: Path, own_version: str, *, must_exist: bool = False) -> tuple[FolderVerdict, str]:
    """Decide whether `path` suits Spyglass `own_version`. Returns (verdict, message to show).

    The first-start page passes must_exist=False because it creates the folder; a start passes
    True, because a folder that has vanished must be reported. Nothing is written.
    """
    if not path.exists():
        if must_exist:
            return FolderVerdict.MISSING, f"The Spyglass data folder {path} is missing."
        return FolderVerdict.OK, ""
    recorded = _recorded_version(path)
    recorded_tuple = _version_tuple(recorded) if recorded else None
    own_tuple = _version_tuple(own_version)
    if recorded_tuple and own_tuple and recorded_tuple > own_tuple:
        return FolderVerdict.NEWER, (
            f"The data folder {path} was last used by Spyglass {recorded}, which is newer than "
            f"this Spyglass {own_version}. Update the Spyglass plugin, then open Spyglass again."
        )
    db = path / DB_NAME
    if db.exists() and not _has_redesign_tables(db):
        return FolderVerdict.OLDER, (
            f"The data folder {path} holds data from an older Spyglass that this version "
            "cannot open. Choose a new, empty folder."
        )
    return FolderVerdict.OK, ""


def record_data_version(data_dir: Path, version: str) -> None:
    """Note the newest Spyglass that has written `data_dir`, so an older one can refuse it later.

    A newer recorded version is kept: the developer entry skips the folder check, and an older
    developer start that overwrote the marker would erase the newer app's guard. A marker that
    cannot be read or compared is replaced.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    recorded = _recorded_version(data_dir)
    recorded_tuple = _version_tuple(recorded) if recorded else None
    own_tuple = _version_tuple(version)
    if recorded_tuple and own_tuple and recorded_tuple > own_tuple:
        return
    _write_marker(data_dir, {**_read_marker(data_dir), "written_by": version})


def _read_marker(folder: Path) -> dict:
    """Everything the folder's marker file holds; an empty dict when it is missing or unreadable."""
    try:
        data = json.loads((folder / VERSION_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_marker(folder: Path, data: dict) -> None:
    """Replace the folder's marker file with `data`."""
    (folder / VERSION_FILE).write_text(json.dumps(data), encoding="utf-8")


def ready_version(data_dir: Path) -> str | None:
    """The version whose start last ran every start-up step on this folder; None when unknown.

    A start of that same version has nothing left to set up or upgrade, so the service may show
    its pages before the slow steps have run. It is read from the marker file, never from the
    database, because the database has not been checked for damage at that point.
    """
    ready = _read_marker(data_dir).get("ready_with")
    return ready if isinstance(ready, str) else None


def record_ready_version(data_dir: Path, version: str) -> None:
    """Note that a start of `version` ran every start-up step on this folder (see ready_version)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    _write_marker(data_dir, {**_read_marker(data_dir), "ready_with": version})
