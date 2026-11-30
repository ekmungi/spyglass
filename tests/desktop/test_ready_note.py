"""Tests for the note that tells a normal start from the first start of a version on a folder."""

import json
from pathlib import Path

from spyglass_service.desktop.datadir import (
    VERSION_FILE,
    ready_version,
    record_data_version,
    record_ready_version,
)


def test_a_folder_without_a_note_has_no_ready_version(tmp_path: Path) -> None:
    assert ready_version(tmp_path) is None


def test_the_ready_version_is_read_back(tmp_path: Path) -> None:
    record_ready_version(tmp_path, "0.81.0")
    assert ready_version(tmp_path) == "0.81.0"


def test_recording_ready_creates_the_folder(tmp_path: Path) -> None:
    folder = tmp_path / "new"
    record_ready_version(folder, "0.81.0")
    assert ready_version(folder) == "0.81.0"


def test_the_two_notes_do_not_erase_each_other(tmp_path: Path) -> None:
    record_data_version(tmp_path, "0.81.0")
    record_ready_version(tmp_path, "0.81.0")
    record_data_version(tmp_path, "0.81.0")
    stored = json.loads((tmp_path / VERSION_FILE).read_text(encoding="utf-8"))
    assert stored == {"written_by": "0.81.0", "ready_with": "0.81.0"}


def test_an_upgrade_is_not_a_ready_start(tmp_path: Path) -> None:
    """After an upgrade the folder is written by the new version but not yet ready with it."""
    record_data_version(tmp_path, "0.80.0")
    record_ready_version(tmp_path, "0.80.0")
    record_data_version(tmp_path, "0.81.0")
    assert ready_version(tmp_path) == "0.80.0"


def test_an_unreadable_note_is_no_ready_version(tmp_path: Path) -> None:
    (tmp_path / VERSION_FILE).write_text("not json", encoding="utf-8")
    assert ready_version(tmp_path) is None
    (tmp_path / VERSION_FILE).write_text(json.dumps(["a list"]), encoding="utf-8")
    assert ready_version(tmp_path) is None
    (tmp_path / VERSION_FILE).write_text(json.dumps({"ready_with": 7}), encoding="utf-8")
    assert ready_version(tmp_path) is None
