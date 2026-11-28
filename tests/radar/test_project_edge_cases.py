"""Tests for the cases an independent review found in the projects and saved-notes modules."""

import time
from pathlib import Path

import pytest
from sqlmodel import Session

from spyglass_service.db import create_db_engine, init_db
from spyglass_service.radar import saved_notes
from spyglass_service.radar.project_review import checked_kept, listed_keys, overview, review
from spyglass_service.radar.project_scan import MAX_LISTED, first_paragraph, note_description, scan_folder
from spyglass_service.radar.projects import MAX_IGNORED, load, name_key, save_project_directory, store_review
from spyglass_service.radar.saved_notes import NoteError, note_text, plain_words


@pytest.fixture
def db(tmp_path):
    """A fresh database, disposed afterwards."""
    engine = create_db_engine(tmp_path / "t.db")
    init_db(engine)
    yield engine
    engine.dispose()


def folder_with(root: Path, names: list[str], note: str | None = "Text.") -> Path:
    """A folder holding one folder per name, each with its own note when `note` is given."""
    for name in names:
        (root / name).mkdir(parents=True)
        if note is not None:
            (root / name / f"{name}.md").write_text(note, encoding="utf-8")
    return root


@pytest.mark.parametrize("properties", [
    "created: 2024-02-30",          # a date that does not exist
    "count: " + "9" * 5000,         # a number too long to read
    "a: &x [*x]",                   # a value that refers to itself
])
def test_a_note_with_properties_that_cannot_be_read_still_gives_its_first_paragraph(properties):
    assert note_description(f"---\n{properties}\n---\n\nThe paragraph.") == "The paragraph."


def test_one_broken_note_does_not_fail_the_whole_folder(tmp_path):
    root = folder_with(tmp_path / "Work", ["Garden", "Kitchen"])
    (root / "Garden" / "Garden.md").write_text("---\ncreated: 2024-02-30\n---\nBeds.", encoding="utf-8")
    scan = scan_folder(root)
    assert scan.holds == "several" and scan.folders[0].description == "Beds."


def test_a_long_run_of_brackets_does_not_stall_the_scan():
    started = time.perf_counter()
    assert len(first_paragraph("[" * 60_000)) <= 600
    assert time.perf_counter() - started < 2


def test_a_name_that_is_not_valid_text_is_left_out(tmp_path):
    root = folder_with(tmp_path / "Work", ["Garden"])
    try:
        (root / "bad\ud800name").mkdir()
    except (OSError, UnicodeError):
        pytest.skip("this file system does not take such a name")
    assert [c.name for c in scan_folder(root).folders] == ["Garden"]


def test_notes_are_read_only_for_the_folders_that_are_listed(tmp_path, monkeypatch):
    from spyglass_service.radar import project_scan

    names = [f"P{i:03d}" for i in range(MAX_LISTED + 5)]
    root = folder_with(tmp_path / "Many", names)
    opened: list[str] = []
    real = project_scan._note_text
    monkeypatch.setattr(project_scan, "_note_text", lambda note: opened.append(note.name) or real(note))
    scan = scan_folder(root)
    assert len(opened) == MAX_LISTED and len(scan.folders) == MAX_LISTED and scan.truncated
    assert scan.reason == f"{MAX_LISTED + 5} of the {MAX_LISTED + 5} folders inside hold their own project note."


def test_a_folder_named_with_two_spaces_is_still_known_after_it_was_kept(db, tmp_path):
    root = folder_with(tmp_path / "Work", ["My  Notes", "Other"])
    with Session(db) as session:
        scan = scan_folder(root)
        kept = checked_kept(scan, "several", [{"name": "My  Notes", "description": "Mine"}])
        store_review(session, folder=scan.folder, holds="several", kept=kept, ignored=["Other"])
        assert [p["name"] for p in load(session)["projects"]] == ["My Notes"]
        rows = {r["name"]: r for r in review(session, scan_folder(root))["several"]}
        state = overview(session)
    assert (rows["My  Notes"]["ticked"], rows["My  Notes"]["new"], rows["My  Notes"]["description"]) == (True, False, "Mine")
    assert state["new"] == [] and [p["missing"] for p in state["projects"]] == [False]
    assert name_key("My  Notes") == name_key("my notes")


def test_a_folder_with_a_name_too_long_for_a_project_arrives_unticked_and_is_refused_by_name(db, tmp_path):
    long_name = "L" * 90
    root = folder_with(tmp_path / "Work", [long_name, "Short"])
    with Session(db) as session:
        scan = scan_folder(root)
        rows = {r["name"]: r for r in review(session, scan)["several"]}
    assert rows[long_name]["ticked"] is False and rows["Short"]["ticked"] is True
    with pytest.raises(ValueError, match="more than 80 characters, so it cannot be kept"):
        checked_kept(scan, "several", [{"name": long_name}])


def test_a_review_of_a_cut_list_keeps_the_projects_it_did_not_show(db):
    with Session(db) as session:
        store_review(session, folder="C:\\Work", holds="several",
                     kept=[{"name": "Alpha"}, {"name": "Zeta"}], ignored=[])
        # Zeta has moved past the end of the list; the review showed Alpha and Beta only.
        store_review(session, folder="C:\\Work", holds="several", kept=[{"name": "Beta"}],
                     ignored=["Alpha"], listed={"alpha", "beta"})
        doc = load(session)
    assert sorted(p["name"] for p in doc["projects"]) == ["Beta", "Zeta"]
    assert all(p["from_folder"] for p in doc["projects"]) and doc["ignored"] == ["Alpha"]


def test_listed_keys_is_none_unless_the_scan_was_cut(tmp_path):
    assert listed_keys(scan_folder(folder_with(tmp_path / "Few", ["A", "B"]))) is None
    many = scan_folder(folder_with(tmp_path / "Many", [f"P{i:03d}" for i in range(MAX_LISTED + 1)], note=None))
    assert listed_keys(many) == {f"p{i:03d}" for i in range(MAX_LISTED)}


def test_a_full_ignored_list_makes_room_for_the_newest_name(db):
    with Session(db) as session:
        store_review(session, folder="C:\\Work", holds="several", kept=[{"name": "Kept"}],
                     ignored=[f"I{i}" for i in range(MAX_IGNORED)])
        save_project_directory(session, [])
        ignored = load(session)["ignored"]
    assert len(ignored) == MAX_IGNORED and ignored[-1] == "Kept" and "I0" not in ignored


@pytest.mark.parametrize(("text", "planted"), [
    ("See http://evil.example/login now", "http://"),
    ("See HTTPS://evil.example", "HTTPS://"),
    ("Open obsidian://open?vault=x", "obsidian://"),
    ("Write to mailto:a@evil.example", "mailto:a"),
    ("Mail me@evil.example", "me@evil"),
    ("Go to www.evil.example", "www.evil"),
    ("%%%", "%%"),
    ("%%%% hidden", "%%"),
])
def test_plain_words_leaves_nothing_that_becomes_a_link_or_a_comment(text, planted):
    assert planted not in plain_words(text)


def test_a_project_name_that_is_not_a_link_is_written_as_plain_words():
    project = {"name": "![[Private note]] #tag", "from_folder": True, "has_note": True}
    text = note_text({"title": "T", "url": "https://example.org/a"}, user_note=None, project=project,
                     day=__import__("datetime").date(2026, 11, 28))
    body = text.split("---", 2)[2]
    assert "Related project: !\\[\\[Private note\\]\\] \\#tag." in body
    assert "![[Private" not in body


def test_a_failed_write_leaves_no_half_written_note(db, tmp_path, monkeypatch):
    from datetime import UTC, datetime

    from spyglass_service.models import Item

    folder = tmp_path / "Inbox"
    folder.mkdir()
    with Session(db) as session:
        item = Item(source="rss", external_id="e1", title="A story", url="https://example.org/a",
                    published_at=datetime(2026, 11, 20, tzinfo=UTC))
        session.add(item)
        session.commit()
        saved_notes.set_folder(session, str(folder))
        real_open = open

        class Failing:
            """A file whose write fails, as on a full disk."""

            def __init__(self, handle):
                self.handle = handle

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self.handle.close()
                return False

            def write(self, data):
                raise OSError("disk full")

        monkeypatch.setattr("builtins.open", lambda path, mode="r", *a, **k: Failing(real_open(path, mode, *a, **k))
                            if mode == "xb" else real_open(path, mode, *a, **k))
        with pytest.raises(NoteError, match="could not write the note"):
            saved_notes.save_note(session, item.id)
    assert list(folder.iterdir()) == []
