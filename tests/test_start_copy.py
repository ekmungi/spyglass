"""Tests for the rule that a start writes a safety copy only when the newest one is old."""

import json
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from spyglass_service import __version__
from spyglass_service.app import create_app
from spyglass_service.backup import (
    START_COPY_MAX_AGE,
    list_backups,
    newest_backup_moment,
    start_copy_is_due,
)
from spyglass_service.config import Settings
from spyglass_service.desktop.datadir import VERSION_FILE

NOW = datetime(2026, 11, 30, 15, 0, 0)


def make_settings(tmp_path: Path) -> Settings:
    """Settings pointing all writable paths into the test's temp directory."""
    return Settings(_env_file=None, data_dir=tmp_path / "data")


def _copy(folder: Path, moment: datetime, suffix: str = "") -> Path:
    """An empty file named like the safety copy written at `moment`."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / moment.strftime(f"spyglass-%Y%m%d-%H%M%S{suffix}.db")
    path.write_bytes(b"")
    return path


def test_a_folder_without_copies_needs_one(tmp_path: Path) -> None:
    assert newest_backup_moment(tmp_path / "backups") is None
    assert start_copy_is_due(tmp_path / "backups", now=NOW)


def test_a_recent_copy_means_none_is_due(tmp_path: Path) -> None:
    _copy(tmp_path, NOW - timedelta(days=3))
    _copy(tmp_path, NOW - timedelta(hours=11, minutes=59))
    assert newest_backup_moment(tmp_path) == NOW - timedelta(hours=11, minutes=59)
    assert not start_copy_is_due(tmp_path, now=NOW)


def test_an_old_copy_means_one_is_due(tmp_path: Path) -> None:
    _copy(tmp_path, NOW - START_COPY_MAX_AGE - timedelta(minutes=1))
    assert start_copy_is_due(tmp_path, now=NOW)


def test_a_copy_of_the_same_second_is_read_by_its_name(tmp_path: Path) -> None:
    _copy(tmp_path, NOW - timedelta(hours=1), suffix="-1")
    assert newest_backup_moment(tmp_path) == NOW - timedelta(hours=1)


def test_a_one_off_copy_does_not_count(tmp_path: Path) -> None:
    """The copy written before a data reset has another name and is not part of the rotation."""
    (tmp_path / NOW.strftime("before-reset-%Y%m%d-%H%M%S.db")).write_bytes(b"")
    assert start_copy_is_due(tmp_path, now=NOW)


def test_a_copy_from_the_future_counts_as_recent(tmp_path: Path) -> None:
    """A clock that was set back must not cause a copy at every start."""
    _copy(tmp_path, NOW + timedelta(hours=2))
    assert not start_copy_is_due(tmp_path, now=NOW)


def _start(settings: Settings) -> None:
    with TestClient(create_app(settings, skip_startup_embed=True)):
        pass


def _age_copies(settings: Settings, age: timedelta) -> None:
    """Rename every copy as if it had been written `age` ago."""
    for index, path in enumerate(list_backups(settings.backups_dir)):
        moment = datetime.now() - age - timedelta(seconds=index)
        path.rename(path.with_name(moment.strftime("spyglass-%Y%m%d-%H%M%S.db")))


def test_a_first_start_always_writes_a_copy(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    _start(settings)
    assert len(list_backups(settings.backups_dir)) == 1


def test_a_normal_start_writes_no_copy_when_one_is_recent(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    _start(settings)
    _start(settings)
    _start(settings)
    assert len(list_backups(settings.backups_dir)) == 1


def test_a_normal_start_writes_a_copy_when_the_newest_is_old(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    _start(settings)
    _age_copies(settings, START_COPY_MAX_AGE + timedelta(hours=1))
    _start(settings)
    assert len(list_backups(settings.backups_dir)) == 2


def test_the_first_start_of_a_new_version_writes_a_copy_even_beside_a_recent_one(
        tmp_path: Path) -> None:
    """An upgrade changes the data, so the state before it is always copied first."""
    settings = make_settings(tmp_path)
    _start(settings)
    marker = settings.data_dir / VERSION_FILE
    marker.write_text(json.dumps({"written_by": "0.0.1", "ready_with": "0.0.1"}), encoding="utf-8")
    _age_copies(settings, timedelta(minutes=5))
    _start(settings)
    assert len(list_backups(settings.backups_dir)) == 2
    assert json.loads(marker.read_text(encoding="utf-8"))["ready_with"] == __version__
