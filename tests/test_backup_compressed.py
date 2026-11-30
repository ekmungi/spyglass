"""Tests for safety copies that are stored compressed, beside older plain ones."""

import gzip
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path

import pytest
from sqlmodel import Session

from spyglass_service import backup as backup_mod
from spyglass_service.backup import (
    BackupSkipped,
    backup_db,
    list_backups,
    newest_backup_moment,
    opened_backup,
    start_copy_is_due,
)
from spyglass_service.db import check_db_integrity, create_db_engine, init_db
from spyglass_service.models import Item

MOMENT = datetime(2026, 11, 30, 3, 0, 0)


def _seed_db(path: Path, items: int = 1) -> None:
    """Create a database at path with `items` stories, so copies have content to verify."""
    engine = create_db_engine(path)
    init_db(engine)
    with Session(engine) as session:
        session.add_all(Item(source="rss", external_id=f"x{n}", title="T" * 200,
                             url=f"https://x.test/{n}") for n in range(items))
        session.commit()
    engine.dispose()


def test_a_copy_is_a_gzip_file_named_db_gz(tmp_path: Path) -> None:
    db = tmp_path / "spyglass.db"
    _seed_db(db)
    copy = backup_db(db, backups_dir=tmp_path / "b", timestamp=MOMENT)
    assert copy is not None
    assert copy.name == "spyglass-20261130-030000.db.gz"
    with copy.open("rb") as raw:
        assert raw.read(2) == b"\x1f\x8b"  # how every gzip file begins


def test_an_unpacked_copy_is_the_database_and_passes_the_damage_check(tmp_path: Path) -> None:
    db = tmp_path / "spyglass.db"
    _seed_db(db, items=3)
    copy = backup_db(db, backups_dir=tmp_path / "b", timestamp=MOMENT)
    assert copy is not None
    with opened_backup(copy) as plain:
        assert plain != copy and plain.exists()
        engine = create_db_engine(plain)
        assert check_db_integrity(engine)
        with Session(engine) as session:
            assert len(session.exec(Item.__table__.select()).all()) == 3
        engine.dispose()
        unpacked = plain
    assert not unpacked.exists()  # the unpacked file is temporary
    assert copy.exists()


def test_a_copy_is_smaller_than_the_database(tmp_path: Path) -> None:
    db = tmp_path / "spyglass.db"
    _seed_db(db, items=500)
    copy = backup_db(db, backups_dir=tmp_path / "b", timestamp=MOMENT)
    assert copy is not None
    assert copy.stat().st_size < db.stat().st_size / 2


def test_an_older_plain_copy_is_opened_as_it_is(tmp_path: Path) -> None:
    plain_copy = tmp_path / "spyglass-20261125-213817.db"
    _seed_db(plain_copy)
    with opened_backup(plain_copy) as plain:
        assert plain == plain_copy
    assert plain_copy.exists()


def test_a_broken_compressed_copy_cannot_be_opened(tmp_path: Path) -> None:
    broken = tmp_path / "spyglass-20261130-030000.db.gz"
    broken.write_bytes(b"not gzip at all")
    with pytest.raises(OSError):
        with opened_backup(broken):
            pass
    assert list(tmp_path.glob("*.part")) == []  # nothing is left behind


def test_no_unfinished_file_is_left_after_a_copy(tmp_path: Path) -> None:
    db = tmp_path / "spyglass.db"
    _seed_db(db)
    folder = tmp_path / "b"
    backup_db(db, backups_dir=folder, timestamp=MOMENT)
    assert [p.name for p in folder.iterdir()] == ["spyglass-20261130-030000.db.gz"]


def test_a_copy_that_fails_leaves_no_file_that_looks_like_a_copy(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "spyglass.db"
    _seed_db(db)
    folder = tmp_path / "b"

    def broken(source: Path, target: Path) -> None:
        target.write_bytes(b"half")
        raise OSError("the disk went away")

    monkeypatch.setattr(backup_mod, "_compress", broken)
    with pytest.raises(OSError, match="the disk went away"):
        backup_db(db, backups_dir=folder, timestamp=MOMENT)
    assert list_backups(folder) == []
    assert list(folder.iterdir()) == []


def test_old_unfinished_files_are_removed_and_young_ones_are_left(tmp_path: Path) -> None:
    db = tmp_path / "spyglass.db"
    _seed_db(db)
    folder = tmp_path / "b"
    folder.mkdir()
    old = folder / "spyglass-20261101-030000.db.part"
    young = folder / "spyglass-20261130-025959.db.gz.part"
    old.write_bytes(b"x")
    young.write_bytes(b"x")
    two_hours_ago = time.time() - 7200
    os.utime(old, (two_hours_ago, two_hours_ago))

    backup_db(db, backups_dir=folder, timestamp=MOMENT)

    assert not old.exists()
    assert young.exists()  # it may belong to a copy that is being written right now


def test_plain_and_compressed_copies_are_listed_together_in_order(tmp_path: Path) -> None:
    for name in ("spyglass-20261129-030000.db", "spyglass-20261130-030000.db.gz",
                 "spyglass-20261128-030000.db.gz", "before-reset-20261130-010000.db.gz",
                 "spyglass-20261130-040000.db.part", "notes.txt"):
        (tmp_path / name).write_bytes(b"x")
    assert [p.name for p in list_backups(tmp_path)] == [
        "spyglass-20261128-030000.db.gz", "spyglass-20261129-030000.db",
        "spyglass-20261130-030000.db.gz"]


def test_the_keep_rule_counts_plain_and_compressed_copies_alike(tmp_path: Path) -> None:
    db = tmp_path / "spyglass.db"
    _seed_db(db)
    folder = tmp_path / "b"
    folder.mkdir()
    # Ten earlier days, half of them plain and half compressed, one copy each.
    for day in range(18, 28):
        ending = ".db" if day % 2 else ".db.gz"
        (folder / f"spyglass-202611{day}-030000{ending}").write_bytes(b"x")

    backup_db(db, backups_dir=folder, timestamp=datetime(2026, 11, 28, 9, 0, 0))

    assert [p.name for p in list_backups(folder)] == [
        "spyglass-20261123-030000.db", "spyglass-20261124-030000.db.gz",
        "spyglass-20261125-030000.db", "spyglass-20261126-030000.db.gz",
        "spyglass-20261127-030000.db", "spyglass-20261128-090000.db.gz"]


def test_a_second_copy_in_the_same_second_gets_its_own_name(tmp_path: Path) -> None:
    db = tmp_path / "spyglass.db"
    _seed_db(db)
    folder = tmp_path / "b"
    folder.mkdir()
    (folder / "spyglass-20261130-030000.db").write_bytes(b"x")  # a plain copy of that second
    first = backup_db(db, backups_dir=folder, keep=-1, timestamp=MOMENT)
    second = backup_db(db, backups_dir=folder, keep=-1, timestamp=MOMENT)
    assert first is not None and second is not None
    assert first.name == "spyglass-20261130-030000-1.db.gz"
    assert second.name == "spyglass-20261130-030000-2.db.gz"


def test_a_copy_needs_one_and_a_half_times_the_database_free(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "spyglass.db"
    _seed_db(db)
    size = db.stat().st_size
    folder = tmp_path / "b"

    monkeypatch.setattr(backup_mod, "_free_bytes", lambda _folder: int(1.5 * size) - 1)
    with pytest.raises(BackupSkipped, match="Backup skipped: the disk has"):
        backup_db(db, backups_dir=folder, timestamp=MOMENT)
    assert list_backups(folder) == []

    monkeypatch.setattr(backup_mod, "_free_bytes", lambda _folder: int(1.5 * size) + 1)
    assert backup_db(db, backups_dir=folder, timestamp=MOMENT) is not None


def test_the_one_off_copy_before_a_reset_is_compressed_and_not_rotated(tmp_path: Path) -> None:
    db = tmp_path / "spyglass.db"
    _seed_db(db)
    folder = tmp_path / "b"
    copy = backup_db(db, backups_dir=folder, keep=-1, stem="before-reset", timestamp=MOMENT)
    assert copy is not None
    assert copy.name == "before-reset-20261130-030000.db.gz"
    assert list_backups(folder) == []  # not a rotating copy
    with opened_backup(copy) as plain:
        connection = sqlite3.connect(plain)
        try:
            assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        finally:
            connection.close()


def test_the_start_rule_reads_the_time_of_a_compressed_copy(tmp_path: Path) -> None:
    (tmp_path / "spyglass-20261130-030000.db.gz").write_bytes(b"x")
    assert newest_backup_moment(tmp_path) == MOMENT
    assert not start_copy_is_due(tmp_path, now=datetime(2026, 11, 30, 14, 59, 0))
    assert start_copy_is_due(tmp_path, now=datetime(2026, 11, 30, 15, 0, 1))


def test_a_compressed_copy_unpacks_with_plain_gzip(tmp_path: Path) -> None:
    """A reader can unpack a copy with any program that reads gzip, without Spyglass."""
    db = tmp_path / "spyglass.db"
    _seed_db(db)
    copy = backup_db(db, backups_dir=tmp_path / "b", timestamp=MOMENT)
    assert copy is not None
    restored = tmp_path / "restored.db"
    restored.write_bytes(gzip.decompress(copy.read_bytes()))
    connection = sqlite3.connect(restored)
    try:
        assert connection.execute("SELECT COUNT(*) FROM item").fetchone()[0] == 1
    finally:
        connection.close()
