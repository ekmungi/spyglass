"""Tests for the check of the data folder and its version note."""

import json
import sqlite3
from pathlib import Path

import pytest

from spyglass_service import __version__
from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.machine.datadir import FolderVerdict, check_data_dir, record_data_version
from spyglass_service.radar.models import RadarDoc


def _make_db(folder: Path, table: str) -> Path:
    """Create spyglass.db in `folder` holding one table with the given name."""
    folder.mkdir(parents=True, exist_ok=True)
    db = folder / "spyglass.db"
    conn = sqlite3.connect(db)
    conn.execute(f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY)')
    conn.commit()
    conn.close()
    return db


def test_empty_or_absent_folder_is_ok(tmp_path: Path) -> None:
    assert check_data_dir(tmp_path / "x", "0.41.0")[0] is FolderVerdict.OK
    assert check_data_dir(tmp_path, "0.41.0")[0] is FolderVerdict.OK


def test_database_without_redesign_tables_is_older(tmp_path: Path) -> None:
    _make_db(tmp_path, "card")
    verdict, message = check_data_dir(tmp_path, "0.41.0")
    assert verdict is FolderVerdict.OLDER
    assert message


def test_database_with_redesign_tables_is_ok(tmp_path: Path) -> None:
    _make_db(tmp_path, RadarDoc.__tablename__)
    assert check_data_dir(tmp_path, "0.41.0")[0] is FolderVerdict.OK


def test_check_changes_nothing(tmp_path: Path) -> None:
    db = _make_db(tmp_path, "card")
    before_bytes, before_mtime = db.read_bytes(), db.stat().st_mtime_ns
    check_data_dir(tmp_path, "0.41.0")
    assert db.read_bytes() == before_bytes
    assert db.stat().st_mtime_ns == before_mtime
    assert sorted(p.name for p in tmp_path.iterdir()) == ["spyglass.db"]


def test_check_leaves_a_wal_database_and_its_folder_untouched(tmp_path: Path) -> None:
    """The service runs its database in WAL mode; a plain read-only open would add -wal and -shm
    files to the folder, so the check must not leave any trace there."""
    db = _make_db(tmp_path, "card")
    conn = sqlite3.connect(db)
    assert conn.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    conn.close()
    names_before = sorted(p.name for p in tmp_path.iterdir())
    bytes_before = db.read_bytes()
    assert check_data_dir(tmp_path, "0.41.0")[0] is FolderVerdict.OLDER
    assert sorted(p.name for p in tmp_path.iterdir()) == names_before
    assert db.read_bytes() == bytes_before


def test_table_still_in_the_wal_file_counts_as_present(tmp_path: Path) -> None:
    """After a crash the newest tables can sit only in the -wal file; the check must see them
    (else it would refuse the user's own data) and still leave the folder as it found it."""
    db = _make_db(tmp_path, "card")
    conn = sqlite3.connect(db)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA wal_autocheckpoint=0")
    conn.execute(f'CREATE TABLE "{RadarDoc.__tablename__}" (id INTEGER PRIMARY KEY)')
    conn.commit()
    try:
        assert (tmp_path / "spyglass.db-wal").stat().st_size > 0
        names_before = sorted(p.name for p in tmp_path.iterdir())
        assert check_data_dir(tmp_path, "0.41.0")[0] is FolderVerdict.OK
        assert sorted(p.name for p in tmp_path.iterdir()) == names_before
    finally:
        conn.close()


def test_check_reads_a_folder_whose_name_looks_percent_encoded(tmp_path: Path) -> None:
    """A folder named like '100%41 x' must be opened literally, not as '100A x'."""
    folder = tmp_path / "100%41 x"
    _make_db(folder, "card")
    assert check_data_dir(folder, "0.41.0")[0] is FolderVerdict.OLDER


def test_folder_used_by_a_newer_version_is_refused(tmp_path: Path) -> None:
    record_data_version(tmp_path, "0.42.0")
    verdict, message = check_data_dir(tmp_path, "0.41.0")
    assert verdict is FolderVerdict.NEWER and "0.42.0" in message


def test_version_compare_is_numeric_not_textual(tmp_path: Path) -> None:
    record_data_version(tmp_path, "0.9.0")
    assert check_data_dir(tmp_path, "0.41.0")[0] is FolderVerdict.OK
    record_data_version(tmp_path, "0.100.0")
    assert check_data_dir(tmp_path, "0.41.0")[0] is FolderVerdict.NEWER


def test_same_or_older_recorded_version_passes(tmp_path: Path) -> None:
    record_data_version(tmp_path, "0.41.0")
    assert check_data_dir(tmp_path, "0.41.0")[0] is FolderVerdict.OK


def test_folder_without_version_file_passes_the_newer_rule(tmp_path: Path) -> None:
    _make_db(tmp_path, RadarDoc.__tablename__)
    assert check_data_dir(tmp_path, "0.41.0")[0] is FolderVerdict.OK


def test_unparsable_version_file_is_not_newer(tmp_path: Path) -> None:
    (tmp_path / "spyglass-data.json").write_text("{not json", encoding="utf-8")
    assert check_data_dir(tmp_path, "0.41.0")[0] is FolderVerdict.OK
    (tmp_path / "spyglass-data.json").write_text('{"written_by": "banana"}', encoding="utf-8")
    assert check_data_dir(tmp_path, "0.41.0")[0] is FolderVerdict.OK


def test_missing_folder_is_refused_for_an_existing_install(tmp_path: Path) -> None:
    assert check_data_dir(tmp_path / "gone", "0.41.0", must_exist=True)[0] is FolderVerdict.MISSING


def test_record_data_version_writes_the_version(tmp_path: Path) -> None:
    record_data_version(tmp_path / "new", "0.41.0")
    written = json.loads((tmp_path / "new" / "spyglass-data.json").read_text(encoding="utf-8"))
    assert written == {"written_by": "0.41.0"}


@pytest.mark.parametrize(("recorded", "own", "kept"), [
    ("0.42.0", "0.41.0", "0.42.0"),   # an older developer start keeps the newer-data guard
    ("0.40.1", "0.41.0", "0.41.0"),   # a newer Spyglass records itself
    ("not-a-version", "0.41.0", "0.41.0"),
])
def test_record_data_version_keeps_the_newer_of_the_two(
        tmp_path: Path, recorded: str, own: str, kept: str) -> None:
    """The developer entry does not run the folder check, so it can start on a folder a newer
    Spyglass used. It must not erase that version, or the newer app's guard is lost."""
    record_data_version(tmp_path, recorded)
    record_data_version(tmp_path, own)
    written = json.loads((tmp_path / "spyglass-data.json").read_text(encoding="utf-8"))
    assert written == {"written_by": kept}


def test_service_start_records_its_version(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    with TestClient(create_app(settings)):
        pass
    written = json.loads((tmp_path / "data" / "spyglass-data.json").read_text(encoding="utf-8"))
    assert written["written_by"] == __version__
