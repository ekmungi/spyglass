"""Consistent SQLite backups: snapshot the live DB and rotate old copies.

Spyglass has no other backup; a hung writer once corrupted the operational DB
with nothing to restore from. This writes a defragmented, transactionally
consistent copy on startup, after each refresh and every night.

Retention keeps the newest two snapshots plus the newest snapshot of each of the previous five
calendar days (local time), so several snapshots taken within one day cannot push every older day
out. A snapshot is skipped, with a plain reason, when the disk is nearly full.

A snapshot is stored compressed (gzip), as `spyglass-YYYYMMDD-HHMMSS.db.gz`: the snapshots are
most of what a data folder holds, and a compressed one is about half the size. Snapshots written
before this (plain `.db` files) are listed and rotated alike. To use a compressed snapshot, unpack
it first (`opened_backup` here, or any unpacking program).
"""

import contextlib
import gzip
import os
import re
import shutil
import sqlite3
import time
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path

# The two forms of a rotating snapshot's name: plain (written before snapshots were compressed)
# and compressed. The timestamp keeps names sortable.
_BACKUP_GLOBS = ("spyglass-*.db", "spyglass-*.db.gz")
# What a compressed snapshot's name ends in, after ".db".
COMPRESSED_SUFFIX = ".gz"
# The end of a file that is still being written. It matches neither form above, so a start that
# is interrupted never leaves a half-written file that looks like a snapshot.
_PART_SUFFIX = ".part"
# A leftover unfinished file is removed once it is this old; a younger one may belong to a
# snapshot that is being written right now.
_LEFTOVER_AGE_S = 3600
# The fast setting: on a 510 MB database it gave 47% of the size in 12 s, where the standard
# setting gave 42% in 30 s.
COMPRESS_LEVEL = 1
# How much is read and written at a time while compressing or unpacking.
_CHUNK_BYTES = 4 * 1024 * 1024
# The start of a rotating snapshot's name. A snapshot with another start (the one taken before a
# reset) is outside the glob above, so rotation neither lists nor deletes it.
DEFAULT_STEM = "spyglass"
# Upper bound on the snapshots kept in total (setting `backup_keep`). The retention rule itself keeps
# at most seven (the newest two plus one for each of the previous five days), so this is its maximum.
DEFAULT_KEEP = 7
# The newest snapshots always kept, however many were taken today.
NEWEST_KEPT = 2
# How many calendar days before the current one keep their newest snapshot.
PREVIOUS_DAYS_KEPT = 5
# A snapshot needs this many times the database's size free on the disk, or it is skipped: the
# plain copy that SQLite writes first, and beside it the compressed file made from it.
FREE_SPACE_FACTOR = 1.5
# The date inside a snapshot name (spyglass-YYYYMMDD-HHMMSS[-n].db).
_NAME_DATE = re.compile(r"^spyglass-(\d{8})-\d{6}")
# The date and time inside a snapshot name.
_NAME_MOMENT = re.compile(r"^spyglass-(\d{8}-\d{6})")
# A service start writes a snapshot only when the newest one is older than this. A snapshot is
# written every night, so on most days one this recent exists at the first start of the day;
# a copy at every start filled the folder with near-identical copies and slowed each start.
START_COPY_MAX_AGE = timedelta(hours=12)


class BackupSkipped(Exception):
    """A snapshot was deliberately not taken; the message is a plain sentence for the run log."""


def list_backups(backups_dir: Path) -> list[Path]:
    """Return existing backup files sorted oldest-first by their timestamped name.

    Names embed YYYYMMDD-HHMMSS, so a plain string sort is chronological. Plain and compressed
    snapshots are listed together. A missing directory yields an empty list rather than an error.
    """
    if not backups_dir.is_dir():
        return []
    found = {path for pattern in _BACKUP_GLOBS for path in backups_dir.glob(pattern)}
    return sorted(found, key=lambda p: p.name)


def _snapshot_moment(path: Path) -> datetime | None:
    """When a snapshot was taken (local time): from its name, else from the file's own time."""
    found = _NAME_MOMENT.match(path.name)
    if found is not None:
        try:
            return datetime.strptime(found.group(1), "%Y%m%d-%H%M%S")
        except ValueError:
            pass
    try:
        return datetime.fromtimestamp(path.stat().st_mtime)
    except OSError:
        return None


def newest_backup_moment(backups_dir: Path) -> datetime | None:
    """When the newest rotating snapshot was taken (local time); None when there is none."""
    moments = [moment for path in list_backups(backups_dir)
               if (moment := _snapshot_moment(path)) is not None]
    return max(moments, default=None)


def start_copy_is_due(backups_dir: Path, now: datetime | None = None) -> bool:
    """True when a service start should write a snapshot: none exists, or the newest is old.

    now: the present local time (replaced in tests). A snapshot dated in the future, after the
    clock was set back, counts as recent.
    """
    newest = newest_backup_moment(backups_dir)
    if newest is None:
        return True
    return (now or datetime.now()) - newest > START_COPY_MAX_AGE


def backup_db(
    db_path: Path,
    *,
    backups_dir: Path | None = None,
    keep: int = DEFAULT_KEEP,
    timestamp: datetime | None = None,
    stem: str = DEFAULT_STEM,
) -> Path | None:
    """Write a consistent, compressed copy of db_path into backups_dir and rotate old copies.

    Uses SQLite's `VACUUM INTO`, which produces a defragmented, transactionally
    consistent single-file snapshot even while WAL mode is active -- no manual
    checkpoint needed. The snapshot is then compressed, and it gets its final name only when it
    is complete. Returns the new backup path, or None if db_path does not
    exist (nothing to back up). backups_dir defaults to a `backups/` folder next
    to the database; keep is the upper bound on how many copies survive rotation (a negative value
    keeps them all). Raises BackupSkipped, without writing anything, when the disk has less than
    one and a half times the database's size free. A `stem` other than the default names a one-off copy
    (for example "before-reset"): it is never rotated, and it does not count as a rotating snapshot.
    """
    if not db_path.exists():
        return None

    target_dir = backups_dir if backups_dir is not None else db_path.parent / "backups"
    target_dir.mkdir(parents=True, exist_ok=True)
    _remove_leftovers(target_dir)
    _require_space(target_dir, db_path)
    moment = timestamp or datetime.now()
    target = _unique_target(target_dir, moment, stem)
    plain = target.with_name(target.name[: -len(COMPRESSED_SUFFIX)] + _PART_SUFFIX)
    packed = target.with_name(target.name + _PART_SUFFIX)

    try:
        # A short-lived read connection is enough; VACUUM INTO reads through the WAL.
        connection = sqlite3.connect(db_path)
        try:
            # The target path is interpolated (VACUUM INTO takes no bind params); the
            # filename is timestamp-derived and quote-escaped, so this is injection-safe.
            escaped = str(plain).replace("'", "''")
            connection.execute(f"VACUUM INTO '{escaped}'")
        finally:
            connection.close()
        _compress(plain, packed)
        os.replace(packed, target)
    finally:
        plain.unlink(missing_ok=True)
        packed.unlink(missing_ok=True)

    if stem == DEFAULT_STEM:
        _rotate(target_dir, keep, moment.date())
    return target


def _compress(source: Path, target: Path) -> None:
    """Write `source` to `target` in gzip form, a piece at a time, and force it onto the disk.

    Forced, because the file gets its final name right afterwards: without it, a power cut
    could leave a file that carries a snapshot's name and holds only part of one.
    """
    with source.open("rb") as plain, target.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=COMPRESS_LEVEL) as packed:
            shutil.copyfileobj(plain, packed, _CHUNK_BYTES)
        raw.flush()
        os.fsync(raw.fileno())


@contextlib.contextmanager
def opened_backup(path: Path) -> Iterator[Path]:
    """Give a plain database file that holds the snapshot `path`, for as long as the block runs.

    A plain snapshot is given as it is. A compressed one is unpacked into a temporary file beside
    it, which is removed afterwards. Raises OSError (or gzip's BadGzipFile, which is one) when
    the snapshot cannot be read or unpacked.
    """
    if path.suffix != COMPRESSED_SUFFIX:
        yield path
        return
    plain = path.with_name(path.name[: -len(COMPRESSED_SUFFIX)] + ".unpacked" + _PART_SUFFIX)
    try:
        with gzip.open(path, "rb") as packed, plain.open("wb") as target:
            shutil.copyfileobj(packed, target, _CHUNK_BYTES)
        yield plain
    finally:
        plain.unlink(missing_ok=True)


def _remove_leftovers(backups_dir: Path) -> None:
    """Remove unfinished files that an interrupted snapshot left behind, once they are old."""
    limit = time.time() - _LEFTOVER_AGE_S
    for leftover in backups_dir.glob(f"*{_PART_SUFFIX}"):
        try:
            if leftover.stat().st_mtime < limit:
                leftover.unlink()
        except OSError:
            continue  # in use, or gone already; the next snapshot tries again


def _unique_target(backups_dir: Path, timestamp: datetime, stem: str = DEFAULT_STEM) -> Path:
    """Pick a not-yet-existing backup path for timestamp.

    On a same-second collision, with a compressed or a plain snapshot, we append a
    numeric suffix (still sorts within the second) until the name is free.
    """
    named = timestamp.strftime(f"{stem}-%Y%m%d-%H%M%S")  # e.g. "spyglass-20260628-001603"

    def free(name: str) -> Path | None:
        packed = backups_dir / f"{name}.db{COMPRESSED_SUFFIX}"
        return None if packed.exists() or (backups_dir / f"{name}.db").exists() else packed

    candidate = free(named)
    suffix = 1
    while candidate is None:
        candidate = free(f"{named}-{suffix}")
        suffix += 1
    return candidate


def _free_bytes(folder: Path) -> int:
    """Free bytes on the disk holding `folder` (replaced in tests)."""
    return shutil.disk_usage(folder).free


def _require_space(folder: Path, db_path: Path) -> None:
    """Raise BackupSkipped unless the disk has room for the plain copy and the compressed file."""
    needed = int(FREE_SPACE_FACTOR * db_path.stat().st_size)
    free = _free_bytes(folder)
    if free < needed:
        raise BackupSkipped(
            f"Backup skipped: the disk has {free // 1_048_576} MB free and a backup needs about "
            f"{needed // 1_048_576} MB.")


def _snapshot_day(path: Path) -> date | None:
    """The local calendar day a snapshot was taken, read from its name; None when unreadable."""
    found = _NAME_DATE.match(path.name)
    if found is None:
        return None
    try:
        return datetime.strptime(found.group(1), "%Y%m%d").date()
    except ValueError:
        return None


def _to_keep(backups: list[Path], today: date) -> set[Path]:
    """The snapshots the retention rule keeps: the newest two, plus the newest of each earlier day.

    `backups` is sorted oldest first. The earlier days are the `PREVIOUS_DAYS_KEPT` calendar days
    before `today`.
    """
    kept = set(backups[-NEWEST_KEPT:])
    wanted = {today - timedelta(days=n) for n in range(1, PREVIOUS_DAYS_KEPT + 1)}
    newest_of_day: dict[date, Path] = {}
    for path in backups:  # later names overwrite earlier ones, leaving each day's newest
        day = _snapshot_day(path)
        if day in wanted:
            newest_of_day[day] = path
    return kept | set(newest_of_day.values())


def _rotate(backups_dir: Path, keep: int, today: date) -> None:
    """Delete the snapshots the rule does not keep, then the oldest ones beyond the bound `keep`."""
    backups = list_backups(backups_dir)
    if keep < 0:
        return
    kept = sorted(_to_keep(backups, today), key=lambda p: p.name)
    survivors = set(kept[max(0, len(kept) - keep):])
    for stale in backups:
        if stale not in survivors:
            stale.unlink()
