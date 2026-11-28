"""Tests for saved notes (radar/saved_notes.py) and their addresses (radar/api/notes.py)."""

import re
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from spyglass_service.config import Settings
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.models import Item
from spyglass_service.radar import saved_notes
from spyglass_service.radar.api import notes as notes_api
from spyglass_service.radar.models import Assessment, ItemExtra, ItemState, dumps, loads
from spyglass_service.radar.projects import save_project_directory, store_review
from spyglass_service.radar.saved_notes import NoteError, note_name, note_text, plain_words, project_text, title_part

DAY = date(2026, 11, 28)


@pytest.fixture
def env(tmp_path):
    """A database with one judged story that carries a reader's note, and an empty notes folder."""
    engine = create_db_engine(tmp_path / "t.db")
    init_db(engine)
    folder = tmp_path / "Inbox"
    folder.mkdir()
    with Session(engine) as session:
        item = Item(source="rss", external_id="e1", title="Soil sensors: cut garden water use by a third?",
                    url="https://example.org/soil-sensors", published_at=datetime(2026, 11, 20, tzinfo=UTC))
        session.add(item)
        session.commit()
        session.add(Assessment(item_id=item.id, tier="top", section="home", kind="news", score=80,
                               what="A two-year trial found that sensors used 34% less water.",
                               why="Your garden plan still assumes a timer.",
                               key_points=dumps(["Savings came after rain.", "Sensors 10 cm deep read best."])))
        session.add(ItemState(item_id=item.id, user_note="Useful for the Garden redesign.\nCheck the price."))
        session.commit()
        item_id = item.id
    yield engine, folder, item_id
    engine.dispose()


def client_for(engine, tmp_path) -> TestClient:
    """An app with only the notes router."""
    app = FastAPI()
    app.include_router(notes_api.router, prefix="/api/radar")
    app.state.engine = engine
    app.state.settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    return TestClient(app)


@pytest.mark.parametrize(("title", "expected"), [
    ("Soil sensors: cut water use?", "Soil sensors cut water use"),
    ('A "quoted" <title> / with \\ marks | and * stars', "A quoted title with marks and stars"),
    ("   ", "Untitled"),
    ("???", "Untitled"),
    ("Ends with dots...  ", "Ends with dots"),
    ("CON", "CON_"),
    ("nul.txt", "nul.txt_"),
    ("x" * 200, "x" * 80),
    ("Line\nbreak\tand tab", "Line break and tab"),
])
def test_title_part(title, expected):
    assert title_part(title) == expected


def test_note_name_has_the_day_first_numbers_copies_and_respects_the_path_limit(tmp_path):
    assert note_name(tmp_path, "Soil sensors", DAY) == "2026-11-28 Soil sensors.md"
    assert note_name(tmp_path, "Soil sensors", DAY, 3) == "2026-11-28 Soil sensors (3).md"
    deep = Path("C:/" + "/".join(["folder" * 5] * 6))
    name = note_name(deep, "word " * 40, DAY)
    assert len(str(deep)) + 1 + len(name) <= saved_notes.PATH_MAX
    assert name.startswith("2026-11-28 word") and name.endswith(".md")


def test_the_folder_is_stored_only_when_it_exists(env, tmp_path):
    engine, folder, _ = env
    with Session(engine) as session:
        assert saved_notes.folder_state(session) == {"folder": None, "found": False}
        assert saved_notes.set_folder(session, f"  {folder}  ") == {"folder": str(folder), "found": True}
        for bad, words in (("relative/x", "full path"), (str(tmp_path / "nope"), "cannot find"),
                           (str(tmp_path / "t.db"), "not a folder"), ("C:/" + "x" * 1100, "too long")):
            with pytest.raises(NoteError, match=words):
                saved_notes.set_folder(session, bad)
        assert saved_notes.get_folder(session) == str(folder)
        assert saved_notes.set_folder(session, "") == {"folder": None, "found": False}


def test_a_note_holds_the_story_the_readers_note_and_the_project_as_plain_text(env):
    engine, folder, item_id = env
    with Session(engine) as session:
        saved_notes.set_folder(session, str(folder))
        save_project_directory(session, [{"name": "Garden redesign"}])
        result = saved_notes.save_note(session, item_id, "garden redesign", today=DAY)
    assert result == {"name": "2026-11-28 Soil sensors cut garden water use by a third.md",
                      "path": str(folder / "2026-11-28 Soil sensors cut garden water use by a third.md"),
                      "project": "Garden redesign"}
    assert (folder / result["name"]).read_text(encoding="utf-8") == """---
title: "Soil sensors: cut garden water use by a third?"
source: "https://example.org/soil-sensors"
saved: 2026-11-28
published: 2026-11-20
project: "Garden redesign"
---

# Soil sensors: cut garden water use by a third?

Related project: Garden redesign.

## Summary

A two-year trial found that sensors used 34% less water.

## Why it matters

Your garden plan still assumes a timer.

## Key points

- Savings came after rain.
- Sensors 10 cm deep read best.

## Your note

Useful for the Garden redesign.
Check the price.

[Read the story](https://example.org/soil-sensors)
"""


def test_the_project_is_a_wiki_link_only_when_its_folder_held_its_own_note(env):
    engine, folder, item_id = env
    with Session(engine) as session:
        saved_notes.set_folder(session, str(folder))
        store_review(session, folder="C:\\Work", holds="several",
                     kept=[{"name": "Garden redesign", "has_note": True}, {"name": "Plain", "has_note": False},
                           {"name": "Odd [name]", "has_note": True}], ignored=[])
        saved_notes.save_note(session, item_id, "Garden redesign", today=DAY)
    text = next(folder.iterdir()).read_text(encoding="utf-8")
    assert 'project: "[[Garden redesign]]"' in text and "Related project: [[Garden redesign]]." in text
    assert project_text({"name": "Plain", "from_folder": True, "has_note": False}) == "Plain"
    assert project_text({"name": "Odd [name]", "from_folder": True, "has_note": True}) == "Odd [name]"
    assert project_text({"name": "Typed", "from_folder": False, "has_note": True}) == "Typed"
    assert project_text(None) is None


def test_a_second_save_writes_a_second_file_and_never_replaces_the_first(env):
    engine, folder, item_id = env
    with Session(engine) as session:
        saved_notes.set_folder(session, str(folder))
        first = saved_notes.save_note(session, item_id, today=DAY)
        (folder / first["name"]).write_text("the reader changed this", encoding="utf-8")
        second = saved_notes.save_note(session, item_id, today=DAY)
        extra = session.exec(select(ItemExtra).where(ItemExtra.item_id == item_id)).first()
    assert second["name"] == "2026-11-28 Soil sensors cut garden water use by a third (2).md"
    assert (folder / first["name"]).read_text(encoding="utf-8") == "the reader changed this"
    assert sorted(p.name for p in folder.iterdir()) == sorted([first["name"], second["name"]])
    assert loads(extra.data, {})["note"]["name"] == second["name"]
    assert "Related project" not in (folder / second["name"]).read_text(encoding="utf-8")


def test_text_that_could_break_the_properties_or_the_link_is_made_safe():
    item = {"title": 'A "title": with\nbreaks --- and #hash', "url": "https://example.org/a)b",
            "published_at": "not a date", "what": "", "why": None, "key_points": [3, ""]}
    text = note_text(item, user_note=None, project=None, day=DAY)
    assert 'title: "A \\"title\\": with breaks --- and #hash"' in text
    assert "published:" not in text and "## Summary" not in text and "## Key points" not in text
    assert "[Read the story](https://example.org/a%29b)" in text
    unsafe = note_text({"title": "T", "url": "javascript:alert(1)"}, user_note=None, project=None, day=DAY)
    assert "javascript" not in unsafe and "Read the story" not in unsafe and "source:" not in unsafe


def test_saving_is_refused_with_a_plain_sentence(env, tmp_path):
    engine, folder, item_id = env
    with Session(engine) as session:
        with pytest.raises(NoteError, match="Choose a folder for saved notes") as none:
            saved_notes.save_note(session, item_id)
        assert none.value.status == 409
        saved_notes.set_folder(session, str(folder))
        with pytest.raises(NoteError, match="no such story") as unknown:
            saved_notes.save_note(session, 999)
        assert unknown.value.status == 404
        with pytest.raises(NoteError, match="not one of your projects") as project:
            saved_notes.save_note(session, item_id, "Secret")
        assert project.value.status == 422
        folder.rmdir()
        with pytest.raises(NoteError, match="cannot find the folder for saved notes"):
            saved_notes.save_note(session, item_id)
    assert not folder.exists()


def test_preview_names_the_file_the_project_hint_and_the_last_save(env):
    engine, folder, item_id = env
    with Session(engine) as session:
        save_project_directory(session, [{"name": "Garden redesign"}, {"name": "Kitchen"}])
        before = saved_notes.preview(session, item_id, today=DAY)
        assert before == {"folder": None, "found": False, "name": None, "project_hint": "Garden redesign", "saved": None}
        saved_notes.set_folder(session, str(folder))
        saved_notes.save_note(session, item_id, "Kitchen", today=DAY)
        after = saved_notes.preview(session, item_id, today=DAY)
    first = "2026-11-28 Soil sensors cut garden water use by a third.md"
    # The name shown is the one the next save would get, because the first name is taken now.
    assert after["name"] == "2026-11-28 Soil sensors cut garden water use by a third (2).md"
    assert after["saved"]["name"] == first and after["saved"]["project"] == "Kitchen"
    assert list(folder.iterdir()) == [folder / first]


def test_the_addresses_choose_the_folder_and_save_a_note(env, tmp_path):
    engine, folder, item_id = env
    client = client_for(engine, tmp_path)
    assert client.get("/api/radar/notes/folder").json() == {"folder": None, "found": False}
    refused = client.post(f"/api/radar/items/{item_id}/note", json={})
    assert refused.status_code == 409 and "Choose a folder" in refused.json()["detail"]
    bad = client.put("/api/radar/notes/folder", json={"folder": str(tmp_path / "nope")})
    assert bad.status_code == 422 and bad.json()["detail"] == "Spyglass cannot find this folder."
    assert client.put("/api/radar/notes/folder", json={"folder": str(folder)}).json() == {"folder": str(folder), "found": True}
    assert client.get(f"/api/radar/items/{item_id}/note").json()["name"].endswith("by a third.md")
    saved = client.post(f"/api/radar/items/{item_id}/note", json={})
    assert saved.status_code == 200 and (folder / saved.json()["name"]).is_file()
    assert client.post("/api/radar/items/999/note", json={}).status_code == 404
    assert client.get("/api/radar/items/999/note").status_code == 404
    assert client.post(f"/api/radar/items/{item_id}/note", json={"project": "Nope"}).status_code == 422
    # A request cannot name the file or the folder.
    assert client.post(f"/api/radar/items/{item_id}/note", json={"name": "..\\evil.md"}).status_code == 422
    assert len(list(folder.iterdir())) == 1


def test_requests_from_another_site_are_refused(env, tmp_path):
    engine, folder, item_id = env
    client = client_for(engine, tmp_path)
    headers = {"sec-fetch-site": "cross-site"}
    assert client.get("/api/radar/notes/folder", headers=headers).status_code == 403
    assert client.put("/api/radar/notes/folder", json={"folder": str(folder)}, headers=headers).status_code == 403
    assert client.post(f"/api/radar/items/{item_id}/note", json={}, headers=headers).status_code == 403
    assert client.get(f"/api/radar/items/{item_id}/note", headers=headers).status_code == 403


def test_a_story_reports_its_saved_note_beside_the_readers_own_note(env):
    from spyglass_service.radar.serialize import radar_items

    engine, folder, item_id = env
    with Session(engine) as session:
        assert radar_items(session, [item_id])[0]["saved_note"] is None
        saved_notes.set_folder(session, str(folder))
        written = saved_notes.save_note(session, item_id, today=DAY)
        story = radar_items(session, [item_id])[0]
    assert story["saved_note"]["name"] == written["name"] and story["saved_note"]["project"] is None


@pytest.mark.parametrize(("text", "expected"), [
    ("Plain words, 34% less: fine.", "Plain words, 34% less: fine."),
    ("![x](https://evil.example/p.png)", "!\\[x\\](https\\://evil.example/p.png)"),
    ("![[Secret note]] and [[link|alias]]", "!\\[\\[Secret note\\]\\] and \\[\\[link\\|alias\\]\\]"),
    ("<img src=x onerror=alert(1)>", "\\<img src=x onerror=alert(1)>"),
    ("```dataviewjs\ncode\n```", "\\`\\`\\`dataviewjs\ncode\n\\`\\`\\`"),
    ("~~~js\ncode", "\\~\\~\\~js\ncode"),
    ("#tag and # heading", "\\#tag and \\# heading"),
    ("> [!danger] call-out\n  > nested", "\\> \\[!danger\\] call-out\n  \\> nested"),
    ("a > b stays", "a > b stays"),
    ("%%hidden%% and $x$ and a|b", "%\\%hidden%\\% and \\$x\\$ and a\\|b"),
    ("back\\slash", "back\\\\slash"),
])
def test_plain_words_escapes_everything_that_starts_markup(text, expected):
    assert plain_words(text) == expected


def test_text_from_the_web_cannot_plant_active_content_in_a_note(env):
    engine, folder, item_id = env
    with Session(engine) as session:
        item = session.get(Item, item_id)
        item.title = "A title with ![[Embed]] and <b>html</b>"
        row = session.exec(select(Assessment).where(Assessment.item_id == item_id)).first()
        row.what = "Summary ![img](https://evil.example/t.png)\n```dataviewjs\ndv.x()\n```"
        row.why = "> [!warning] fake call-out #tag"
        row.key_points = dumps(["<script>alert(1)</script>", "[click](https://evil.example)"])
        session.add(item)
        session.add(row)
        session.commit()
        saved_notes.set_folder(session, str(folder))
        written = saved_notes.save_note(session, item_id, today=DAY)
    text = (folder / written["name"]).read_text(encoding="utf-8")
    body = text.split("---", 2)[2]
    for planted in ("![[", "![img]", "```", "<b>", "<script>", "[click](", "\n> [!", " #tag"):
        assert not re.search(r"(?<!\\)" + re.escape(planted), body), planted
    # The reader's own note is theirs and is written as typed; the link to the story stays a link.
    assert "Useful for the Garden redesign.\nCheck the price." in body
    assert "[Read the story](https://example.org/soil-sensors)" in body


def test_a_page_on_another_local_port_cannot_choose_the_folder_or_save_a_note(env, tmp_path):
    engine, folder, item_id = env
    client = client_for(engine, tmp_path)
    headers = {"sec-fetch-site": "same-site"}
    assert client.get("/api/radar/notes/folder", headers=headers).status_code == 403
    assert client.put("/api/radar/notes/folder", json={"folder": str(folder)}, headers=headers).status_code == 403
    assert client.get(f"/api/radar/items/{item_id}/note", headers=headers).status_code == 403
    assert client.post(f"/api/radar/items/{item_id}/note", json={}, headers=headers).status_code == 403
    assert client.get("/api/radar/notes/folder", headers={"sec-fetch-site": "same-origin"}).status_code == 200
    assert list(folder.iterdir()) == []
