"""Tests for the review screen's data (radar/project_review.py)."""

from pathlib import Path

import pytest
from sqlmodel import Session

from spyglass_service.db import create_db_engine, init_db
from spyglass_service.radar.project_review import checked_kept, overview, review
from spyglass_service.radar.project_scan import scan_folder
from spyglass_service.radar.projects import save_project_directory, store_review


@pytest.fixture
def db(tmp_path):
    """A fresh database, disposed afterwards."""
    engine = create_db_engine(tmp_path / "t.db")
    init_db(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def work(tmp_path) -> Path:
    """A folder of three folders, two of which hold their own note."""
    root = tmp_path / "Work"
    for name, text in (("Garden", "A new plan for the beds."), ("Kitchen", "Plans for the kitchen.")):
        (root / name).mkdir(parents=True)
        (root / name / f"{name}.md").write_text(text, encoding="utf-8")
    (root / "Templates").mkdir()
    return root


def test_the_first_time_every_folder_arrives_ticked(db, work):
    with Session(db) as session:
        result = review(session, scan_folder(work))
    assert (result["holds"], result["first_time"], result["name"]) == ("several", True, "Work")
    assert [(r["name"], r["ticked"], r["new"], r["from_note"]) for r in result["several"]] == [
        ("Garden", True, False, True), ("Kitchen", True, False, True), ("Templates", True, False, False)]
    assert result["one"]["name"] == "Work" and result["one"]["ticked"] is True


def test_a_typed_project_with_a_folders_name_keeps_its_description(db, work):
    with Session(db) as session:
        save_project_directory(session, [{"name": "garden", "description": "My own words"}])
        row = review(session, scan_folder(work))["several"][0]
    assert (row["name"], row["description"], row["from_note"], row["ticked"]) == ("Garden", "My own words", False, True)


def test_later_the_earlier_choices_are_kept_and_a_new_folder_is_unticked(db, work):
    with Session(db) as session:
        store_review(session, folder=str(work), holds="several",
                     kept=[{"name": "Garden", "description": "Reworded"}], ignored=["Templates", "Kitchen"])
        (work / "Balcony").mkdir()
        result = review(session, scan_folder(work))
    assert result["first_time"] is False
    assert [(r["name"], r["ticked"], r["new"]) for r in result["several"]] == [
        ("Balcony", False, True), ("Garden", True, False), ("Kitchen", False, False), ("Templates", False, False)]
    assert result["several"][1]["description"] == "Reworded"


def test_the_readers_earlier_answer_stands_for_the_same_folder(db, work):
    with Session(db) as session:
        store_review(session, folder=str(work), holds="one", kept=[{"name": "Work"}], ignored=[])
        assert review(session, scan_folder(work))["holds"] == "one"


def test_overview_reports_the_folder_and_what_is_new(db, work):
    with Session(db) as session:
        assert overview(session) == {"folder": None, "holds": None, "folder_found": False,
                                     "projects": [], "inside": None, "ignored": 0, "new": []}
        store_review(session, folder=str(work), holds="several",
                     kept=[{"name": "Garden"}, {"name": "Gone"}], ignored=["Templates"])
        result = overview(session)
    assert (result["folder_found"], result["inside"], result["ignored"], result["new"]) == (True, 3, 1, ["Kitchen"])
    assert [(p["name"], p["missing"]) for p in result["projects"]] == [("Garden", False), ("Gone", True)]


def test_overview_keeps_the_projects_when_the_folder_is_gone(db, tmp_path):
    with Session(db) as session:
        store_review(session, folder=str(tmp_path / "nope"), holds="several", kept=[{"name": "A"}], ignored=[])
        result = overview(session)
    assert result["folder_found"] is False and result["inside"] is None
    assert [(p["name"], p["missing"]) for p in result["projects"]] == [("A", False)]


def test_only_folders_the_scan_found_can_be_kept(work):
    scan = scan_folder(work)
    assert checked_kept(scan, "several", [{"name": "garden", "description": "x", "has_note": False}]) == [
        {"name": "Garden", "description": "x", "has_note": True}]
    assert checked_kept(scan, "one", [{"name": "Work"}]) == [{"name": "Work", "description": "", "has_note": False}]
    with pytest.raises(ValueError, match="not a folder Spyglass found"):
        checked_kept(scan, "several", [{"name": "Invented"}])
    with pytest.raises(ValueError, match="not a folder Spyglass found"):
        checked_kept(scan, "one", [{"name": "Garden"}])
    with pytest.raises(ValueError, match="several projects or is one"):
        checked_kept(scan, "unclear", [])
