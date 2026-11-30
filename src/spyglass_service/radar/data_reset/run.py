"""The two resets of Settings, "Danger zone", from the first check to the answer.

The order is fixed, and every step before the database part can stop the reset with nothing deleted:
refuse while a collection runs, check that the key store can be read (for "everything"), make one
backup of the database and open it to see that it is whole, empty the database in one transaction, and
only then remove files, key store entries and what the running service holds in memory.

This is by hand only. It takes the web application's state, which an action of the registry and a tool
of the tool server never have, and nothing in either of them names this package.
"""

import logging
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from spyglass_service.backup import BackupSkipped, backup_db, opened_backup
from spyglass_service.radar.data_reset import database, files, keys, memory
from spyglass_service.radar.data_reset.plan import (
    KEPT_BY_BOTH,
    KEPT_BY_DATA,
    REMOVED_BY_BOTH,
    REMOVED_BY_EVERYTHING,
    SCOPES,
)
from spyglass_service.radar.sources._common import capture_sources_lock

logger = logging.getLogger(__name__)

# The start of the backup's name: it says the copy was made before a reset, and it is not a rotating
# snapshot, so the nightly rotation never deletes it.
BACKUP_STEM = "before-reset"
# Held for the whole reset, so two resets never run at once.
RESET_LOCK = threading.Lock()

NOTHING = "Nothing was deleted."
BUSY = f"Spyglass is collecting or judging stories right now. {NOTHING} Try again when it has finished."
ALREADY = f"A reset is already running. {NOTHING}"
KEY_STORE = (f"This computer's key store cannot be read right now, so Spyglass cannot tell which keys "
             f"to remove. {NOTHING}")


class ResetRefused(Exception):
    """The reset was not started because of the state of the service; the message is a plain sentence."""


class ResetFailed(Exception):
    """The reset stopped without deleting anything, or the database part failed; the message says so."""


@contextmanager
def _quiet(scheduler) -> Iterator[bool]:
    """Hold off every collection: the scheduler's cycle lock and the lock of the Slack and mail reads.

    Yields False, holding nothing, when either is taken (a collection is running).
    """
    if not capture_sources_lock.acquire(blocking=False):
        yield False
        return
    try:
        if scheduler is None:
            yield True
        else:
            with scheduler.held_for_reset() as free:
                yield free
    finally:
        capture_sources_lock.release()


def _opens(path: Path) -> bool:
    """Whether the copy opens as a database, passes SQLite's quick check and holds the stories table.

    The copy is stored compressed, so it is unpacked into a temporary file for the check: the
    reset deletes nothing unless the very file it leaves behind can be turned back into a database.
    """
    try:
        with opened_backup(path) as plain:
            connection = sqlite3.connect(f"{plain.as_uri()}?mode=ro", uri=True)
            try:
                ok = connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
                has = connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'item'").fetchone()
                return bool(ok and has)
            finally:
                connection.close()
    except (sqlite3.Error, OSError, EOFError):
        return False


def _backup(settings) -> str:
    """Make the one backup of the reset and return its file name; raise ResetFailed when it cannot be made."""
    try:
        path = backup_db(Path(settings.db_path), backups_dir=Path(settings.backups_dir), keep=-1,
                         stem=BACKUP_STEM)
    except BackupSkipped as skipped:
        raise ResetFailed(f"{NOTHING} The backup was not made. {skipped}") from None
    except Exception as error:  # noqa: BLE001 -- any failure means no safe copy, so no reset
        logger.exception("the backup before a reset failed")
        reason = error.strerror if isinstance(error, OSError) and error.strerror else type(error).__name__
        raise ResetFailed(f"{NOTHING} The backup could not be made ({reason}), and nothing is deleted "
                          "without one.") from None
    if path is None or not _opens(path):
        if path is not None:
            path.unlink(missing_ok=True)  # the copy this very call made, which is no use
        raise ResetFailed(f"{NOTHING} The backup could not be made or did not open, and nothing is "
                          "deleted without one.")
    return path.name


def _answer(scope: str, backup: str, environment: list[str], problems: list[str]) -> dict:
    """The reply: what was removed, what was kept, the backup's name and anything that stayed by accident."""
    everything = scope == "everything"
    removed = [*REMOVED_BY_BOTH, *(REMOVED_BY_EVERYTHING if everything else ())]
    kept = [*(() if everything else KEPT_BY_DATA), *KEPT_BY_BOTH]
    kept += [f"{name} comes from this computer's environment, not from Spyglass, so it stays."
             for name in environment]
    return {"done": True, "scope": scope, "backup": backup, "kept": kept, "removed": removed,
            "problems": problems}


def run_reset(app_state, scope: str) -> dict:
    """Run one reset of `scope` ("data" or "everything") and return the reply.

    Args:
        app_state: The web application's state (its settings, database engine, service state and
            scheduler).
        scope: "data" or "everything".

    Raises:
        ResetRefused: A collection is running, another reset is running, or the key store cannot be
            read; nothing was done.
        ResetFailed: The backup could not be made, or the database part failed and was undone; the
            data is as it was.
    """
    if scope not in SCOPES:
        raise ValueError(f"unknown scope: {scope}")
    if not RESET_LOCK.acquire(blocking=False):
        raise ResetRefused(ALREADY)
    try:
        return _reset(app_state, scope)
    finally:
        RESET_LOCK.release()


def _reset(app_state, scope: str) -> dict:
    """The steps of a reset, with the service quiet; see the module text for the order."""
    settings, engine = app_state.settings, app_state.engine
    everything = scope == "everything"
    with _quiet(getattr(app_state, "radar_scheduler", None)) as free:
        if not free:
            raise ResetRefused(BUSY)
        # What the key store holds is worked out before the engine list is emptied, which names the servers.
        names = keys.entry_names(engine) if everything else []
        environment = keys.environment_keys(settings) if everything else []
        if everything and not keys.key_store_readable(settings, names):
            raise ResetRefused(KEY_STORE)
        backup = _backup(settings)
        try:
            database.empty_database(engine, scope)
        except Exception as error:  # noqa: BLE001 -- the transaction was undone; say so plainly
            logger.exception("the reset of the database failed and was undone")
            raise ResetFailed(f"{NOTHING} The database could not be emptied ({type(error).__name__}), so "
                              f"it was left as it was. The backup {backup} was made first.") from None
        problems = files.remove_files(Path(settings.data_dir), scope,
                                      default_preferences_note=settings.preferences_note_path is None)
        if everything:
            problems += keys.delete_entries(settings, names)
        memory.forget_in_memory(app_state, scope)
    logger.info("reset (%s) done; backup %s; %d problems", scope, backup, len(problems))
    return _answer(scope, backup, environment, problems)
