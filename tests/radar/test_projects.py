"""Tests for the reader's kept projects (radar/projects.py)."""

import pytest
from sqlmodel import Session

from spyglass_service.db import create_db_engine, init_db
from spyglass_service.radar.models import RadarDoc, dumps, loads
from spyglass_service.radar.projects import (
    DOC_KEY,
    MAX_ENTRIES,
    cleaned_projects,
    described_projects,
    load,
    project_directory,
    project_from_note,
    same_path,
    save_project_directory,
    store_review,
)


@pytest.fixture
def db(tmp_path):
    """A fresh database, disposed afterwards."""
    engine = create_db_engine(tmp_path / "t.db")
    init_db(engine)
    yield engine
    engine.dispose()


def put_doc(session: Session, body: object) -> None:
    """Store a raw projects document."""
    session.add(RadarDoc(key=DOC_KEY, body=dumps(body)))
    session.commit()


def test_an_empty_database_has_no_projects_and_no_folder(db):
    with Session(db) as session:
        assert load(session) == {"folder": None, "holds": None, "projects": [], "ignored": []}
        assert project_directory(session) == []
        assert described_projects(session) == []


def test_the_earlier_list_is_read_as_projects_typed_by_hand(db):
    with Session(db) as session:
        put_doc(session, [{"name": "Alpha", "description": "Imaging research"}, {"description": "no name"}])
        assert load(session)["projects"] == [
            {"name": "Alpha", "description": "Imaging research", "from_folder": False, "has_note": False}]
        assert described_projects(session) == [{"name": "Alpha", "description": "Imaging research"}]


def test_a_corrupt_document_counts_as_empty(db):
    with Session(db) as session:
        session.add(RadarDoc(key=DOC_KEY, body="{not json"))
        session.commit()
        assert described_projects(session) == []
        assert project_directory(session) == []


def test_a_project_without_a_description_is_kept_and_shown_to_the_ai_by_name(db):
    with Session(db) as session:
        stored = save_project_directory(session, [
            {"name": "  Alpha\n", "description": " Imaging\tresearch "}, {"name": "Beta"}])
        assert stored == [
            {"name": "Alpha", "description": "Imaging research", "from_folder": False, "has_note": False},
            {"name": "Beta", "description": "", "from_folder": False, "has_note": False}]
        assert described_projects(session) == [
            {"name": "Alpha", "description": "Imaging research"}, {"name": "Beta", "description": ""}]
        assert [p["in_vault"] for p in project_directory(session, object())] == [True, True]


@pytest.mark.parametrize("entries", [
    "not a list",
    [{"description": "no name"}],
    [{"name": "   "}],
    [{"name": "x" * 81}],
    [{"name": "A", "description": "y" * 601}],
    [{"name": "Alpha"}, {"name": "alpha"}],
    [{"name": f"P{i}"} for i in range(MAX_ENTRIES + 1)],
])
def test_an_invalid_list_is_refused_and_nothing_is_stored(db, entries):
    with Session(db) as session:
        with pytest.raises(ValueError):
            save_project_directory(session, entries)
        assert session.get(RadarDoc, DOC_KEY) is None


def test_the_request_cannot_claim_that_a_project_came_from_the_folder(db):
    with Session(db) as session:
        stored = save_project_directory(session, [{"name": "Alpha", "from_folder": True, "has_note": True}])
        assert stored[0]["from_folder"] is False and stored[0]["has_note"] is False


def test_a_review_keeps_typed_projects_and_marks_the_kept_folders(db):
    with Session(db) as session:
        save_project_directory(session, [{"name": "By hand", "description": "Typed"},
                                         {"name": "garden", "description": "Typed before"}])
        store_review(session, folder="C:\\Work", holds="several",
                     kept=[{"name": "Garden", "description": "From the note", "has_note": True}],
                     ignored=["Templates", "Garden"])
        doc = load(session)
        assert doc["folder"] == "C:\\Work" and doc["holds"] == "several"
        assert doc["ignored"] == ["Templates"]
        assert doc["projects"] == [
            {"name": "By hand", "description": "Typed", "from_folder": False, "has_note": False},
            {"name": "Garden", "description": "From the note", "from_folder": True, "has_note": True}]


def test_a_second_review_of_the_same_folder_replaces_its_projects(db):
    with Session(db) as session:
        store_review(session, folder="C:\\Work", holds="several",
                     kept=[{"name": "A"}, {"name": "B"}], ignored=[])
        store_review(session, folder="c:\\work\\", holds="one", kept=[{"name": "Work"}], ignored=["A"])
        doc = load(session)
        assert [p["name"] for p in doc["projects"]] == ["Work"]
        assert doc["holds"] == "one" and doc["ignored"] == []


def test_projects_of_an_earlier_folder_stay_as_typed_by_hand(db):
    with Session(db) as session:
        store_review(session, folder="C:\\Old", holds="several", kept=[{"name": "A", "has_note": True}], ignored=[])
        store_review(session, folder="C:\\New", holds="several", kept=[{"name": "B"}], ignored=[])
        assert load(session)["projects"] == [
            {"name": "A", "description": "", "from_folder": False, "has_note": False},
            {"name": "B", "description": "", "from_folder": True, "has_note": False}]


def test_a_review_needs_an_answer_and_a_valid_list(db):
    with Session(db) as session:
        with pytest.raises(ValueError, match="several projects or is one"):
            store_review(session, folder="C:\\Work", holds="unclear", kept=[], ignored=[])
        with pytest.raises(ValueError, match="listed twice"):
            store_review(session, folder="C:\\Work", holds="several", kept=[{"name": "A"}, {"name": "a"}], ignored=[])
        assert session.get(RadarDoc, DOC_KEY) is None


def test_taking_a_folder_project_off_the_list_ignores_it(db):
    with Session(db) as session:
        store_review(session, folder="C:\\Work", holds="several",
                     kept=[{"name": "A", "has_note": True}, {"name": "B"}], ignored=["C"])
        stored = save_project_directory(session, [{"name": "a", "description": "Reworded"}, {"name": "New"}])
        assert stored == [
            {"name": "a", "description": "Reworded", "from_folder": True, "has_note": True},
            {"name": "New", "description": "", "from_folder": False, "has_note": False}]
        assert load(session)["ignored"] == ["C", "B"]


def test_clearing_the_folder_keeps_the_projects_as_typed_by_hand(db):
    with Session(db) as session:
        store_review(session, folder="C:\\Work", holds="several", kept=[{"name": "A", "has_note": True}], ignored=["C"])
        save_project_directory(session, [{"name": "A"}], clear_folder=True)
        assert load(session) == {"folder": None, "holds": None, "ignored": [], "projects": [
            {"name": "A", "description": "", "from_folder": False, "has_note": False}]}
        assert loads(session.get(RadarDoc, DOC_KEY).body, None)["folder"] is None


def test_cleaned_projects_keeps_the_flags_it_is_given():
    assert cleaned_projects([{"name": "A", "from_folder": True, "has_note": True}]) == [
        {"name": "A", "description": "", "from_folder": True, "has_note": True}]


@pytest.mark.parametrize(("a", "b", "same"), [
    ("C:\\Work", "c:\\work\\", True), ("C:\\Work", "C:\\Other", False), (None, "C:\\Work", False), ("", "", False)])
def test_same_path(a, b, same):
    assert same_path(a, b) is same


@pytest.mark.parametrize(("note", "expected"), [
    ("for the beta project, maybe", "Beta Project"),
    ("Useful for Alpha.", "Alpha"),
    ("alphabet soup", None),
    ("an ai paper", None),
    ("an AI paper", "AI"),
    (None, None),
])
def test_project_from_note(note, expected):
    assert project_from_note(note, ["Alpha", "Beta", "Beta Project", "AI"]) == expected
