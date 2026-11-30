"""Tests for the full-text search that stores each article text once, and for its one-time change."""

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session

from spyglass_service import __version__
from spyglass_service import search_index as search_index_mod
from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.content_store import (
    delete_content,
    get_fulltext,
    search_fulltext,
    store_fulltext,
)
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.desktop.datadir import ready_version
from spyglass_service.models import Item
from spyglass_service.search_index import (
    CURRENT,
    FAILED,
    MIGRATED,
    compact_database,
    migrate_search_index,
)

# Texts with words that no other text shares, so each query has one known answer.
TEXTS = {
    1: "The heron stood in the shallow water and waited for the tide.",
    2: "A lighthouse keeper wrote about copper lamps and winter storms.",
    3: "Bakers in the old town still knead rye dough before sunrise.",
}
QUERIES = ["heron", "copper lamps", "rye dough", "winter", "nothingmatchesthis", "the"]


def make_settings(tmp_path: Path) -> Settings:
    """Settings pointing all writable paths into the test's temp directory."""
    return Settings(_env_file=None, data_dir=tmp_path / "data")


def _add_items(engine, ids) -> None:
    with Session(engine) as session:
        session.add_all(Item(id=i, source="rss", external_id=f"x{i}", title=f"Story {i}",
                             url=f"https://x.test/{i}") for i in ids)
        session.commit()


def _new_engine(tmp_path: Path, name: str = "spy.db"):
    """A new database in the present form, with three stories and no stored text yet."""
    engine = create_db_engine(tmp_path / name)
    init_db(engine)
    _add_items(engine, TEXTS)
    return engine


def _legacy_engine(tmp_path: Path, name: str = "old.db", filler: int = 0):
    """A database as an earlier version left it: the search keeps its own copy of each text.

    filler: further stories with a long text each, to give the file a size worth compacting.
    """
    engine = create_db_engine(tmp_path / name)
    init_db(engine)
    texts = dict(TEXTS)
    texts.update({100 + n: f"filler{n} " + "lorem ipsum dolor sit amet " * 400 for n in range(filler)})
    _add_items(engine, texts)
    with engine.begin() as conn:
        for trigger in ("stored", "removed", "changed"):
            conn.execute(text(f"DROP TRIGGER content_fts_{trigger}"))
        conn.execute(text("DROP TABLE content_fts"))
        conn.execute(text("CREATE VIRTUAL TABLE content_fts USING fts5(body, item_id UNINDEXED)"))
        for item_id, body in texts.items():
            conn.execute(text("INSERT INTO content (item_id, markdown, text_chars, status, fetched_at) "
                              "VALUES (:i, :m, :n, 'ok', '2026-11-30 00:00:00')"),
                         {"i": item_id, "m": body, "n": len(body)})
            conn.execute(text("INSERT INTO content_fts (body, item_id) VALUES (:m, :i)"),
                         {"i": item_id, "m": body})
    return engine


def _tables(engine) -> set[str]:
    with engine.connect() as conn:
        return {row[0] for row in conn.execute(text("SELECT name FROM sqlite_master"))}


def _answers(engine) -> dict[str, list[tuple[int, str]]]:
    """What each query finds in the stored text: the story and the highlighted passage."""
    found = {}
    with engine.connect() as conn:
        for query in QUERIES:
            quoted = " ".join(f'"{term}"' for term in query.split())
            rows = conn.execute(
                text("SELECT item_id, snippet(content_fts, 0, '[', ']', '...', 12) "
                     "FROM content_fts WHERE content_fts MATCH :q ORDER BY item_id"),
                {"q": quoted}).all()
            found[query] = [(row[0], row[1]) for row in rows]
    return found


def _index_is_sound(engine) -> None:
    """FTS5's own check that the index agrees with the texts it reads; raises when it does not."""
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO content_fts(content_fts, rank) VALUES ('integrity-check', 1)"))


# --- a new database ----------------------------------------------------------------------------------

def test_a_new_database_stores_each_text_once(tmp_path: Path) -> None:
    engine = _new_engine(tmp_path)
    tables = _tables(engine)
    assert "content_fts" in tables
    assert "content_fts_content" not in tables  # the search's own copy of the text
    assert {"content_fts_stored", "content_fts_removed", "content_fts_changed"} <= tables
    engine.dispose()


def test_storing_changing_and_removing_a_text_keeps_the_search_right(tmp_path: Path) -> None:
    engine = _new_engine(tmp_path)
    store_fulltext(engine, item_id=1, markdown=TEXTS[1])
    store_fulltext(engine, item_id=2, markdown=TEXTS[2])
    assert [hit["item_id"] for hit in search_fulltext(engine, "heron")] == [1]
    assert "[heron]" in search_fulltext(engine, "heron")[0]["snippet"]

    store_fulltext(engine, item_id=1, markdown="Now the story is about otters instead.")
    assert search_fulltext(engine, "heron") == []
    assert [hit["item_id"] for hit in search_fulltext(engine, "otters")] == [1]

    delete_content(engine, 1)
    assert search_fulltext(engine, "otters") == []
    assert get_fulltext(engine, 1) is None
    assert [hit["item_id"] for hit in search_fulltext(engine, "copper")] == [2]
    _index_is_sound(engine)
    engine.dispose()


def test_a_change_made_outside_the_store_functions_still_reaches_the_search(tmp_path: Path) -> None:
    """The rules live in the database, so any writer keeps the index in step."""
    engine = _new_engine(tmp_path)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO content (item_id, markdown, text_chars, status, fetched_at) "
                          "VALUES (3, :m, 10, 'ok', '2026-11-30 00:00:00')"), {"m": TEXTS[3]})
    assert [hit["item_id"] for hit in search_fulltext(engine, "rye")] == [3]
    with engine.begin() as conn:
        conn.execute(text("UPDATE content SET markdown = 'only barley now' WHERE item_id = 3"))
    assert search_fulltext(engine, "rye") == []
    assert [hit["item_id"] for hit in search_fulltext(engine, "barley")] == [3]
    with engine.begin() as conn:
        conn.execute(text("UPDATE content SET status = 'ok' WHERE item_id = 3"))  # text unchanged
        conn.execute(text("DELETE FROM content"))
    assert search_fulltext(engine, "barley") == []
    _index_is_sound(engine)
    engine.dispose()


def test_an_empty_or_failed_text_does_not_disturb_the_search(tmp_path: Path) -> None:
    engine = _new_engine(tmp_path)
    store_fulltext(engine, item_id=1, markdown="", status="failed", error="no page")
    store_fulltext(engine, item_id=2, markdown=TEXTS[2])
    store_fulltext(engine, item_id=1, markdown=TEXTS[1])
    assert [hit["item_id"] for hit in search_fulltext(engine, "heron")] == [1]
    delete_content(engine, 1)
    delete_content(engine, 1)  # a second removal is a no-op
    _index_is_sound(engine)
    engine.dispose()


def test_setting_up_the_tables_twice_changes_nothing(tmp_path: Path) -> None:
    engine = _new_engine(tmp_path)
    store_fulltext(engine, item_id=1, markdown=TEXTS[1])
    init_db(engine)
    assert [hit["item_id"] for hit in search_fulltext(engine, "heron")] == [1]
    assert migrate_search_index(engine) == CURRENT
    engine.dispose()


# --- the one-time change of an existing database --------------------------------------------------------

def test_the_change_gives_the_same_answers_and_drops_the_second_copy(tmp_path: Path) -> None:
    engine = _legacy_engine(tmp_path)
    assert "content_fts_content" in _tables(engine)
    before = _answers(engine)
    assert before["heron"] and before["copper lamps"] and before["the"]

    assert migrate_search_index(engine) == MIGRATED

    assert _answers(engine) == before
    tables = _tables(engine)
    assert "content_fts_content" not in tables
    assert {"content_fts_stored", "content_fts_removed", "content_fts_changed"} <= tables
    with engine.connect() as conn:
        entries = conn.execute(text("SELECT COUNT(*) FROM content_fts_docsize")).scalar_one()
    assert entries == len(TEXTS)
    _index_is_sound(engine)
    engine.dispose()


def test_after_the_change_the_store_functions_work_as_on_a_new_database(tmp_path: Path) -> None:
    engine = _legacy_engine(tmp_path)
    assert migrate_search_index(engine) == MIGRATED
    store_fulltext(engine, item_id=1, markdown="A wholly new text about falcons.")
    assert search_fulltext(engine, "heron") == []
    assert [hit["item_id"] for hit in search_fulltext(engine, "falcons")] == [1]
    delete_content(engine, 2)
    assert search_fulltext(engine, "copper") == []
    _index_is_sound(engine)
    engine.dispose()


def test_the_change_runs_once(tmp_path: Path) -> None:
    engine = _legacy_engine(tmp_path)
    assert migrate_search_index(engine) == MIGRATED
    assert migrate_search_index(engine) == CURRENT
    engine.dispose()


def test_a_database_that_does_not_exist_yet_needs_no_change(tmp_path: Path) -> None:
    engine = create_db_engine(tmp_path / "never-opened.db")
    assert migrate_search_index(engine) == CURRENT
    engine.dispose()


@pytest.mark.parametrize("broken", ["REBUILD_SQL", "_CHECK_SQL"])
def test_a_failure_in_the_middle_leaves_the_old_search_working(
        tmp_path: Path, monkeypatch, broken: str) -> None:
    engine = _legacy_engine(tmp_path)
    before = _answers(engine)
    tables_before = _tables(engine)
    monkeypatch.setattr(search_index_mod, broken, "INSERT INTO no_such_table VALUES (1)")

    assert migrate_search_index(engine) == FAILED

    assert _tables(engine) == tables_before  # the old table and its own copy are still there
    assert _answers(engine) == before
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM content")).scalar_one() == len(TEXTS)

    # With the old form still in place, storing and removing a text keeps the old search right.
    store_fulltext(engine, item_id=1, markdown="A wholly new text about falcons.")
    assert [hit["item_id"] for hit in search_fulltext(engine, "falcons")] == [1]
    assert search_fulltext(engine, "heron") == []
    delete_content(engine, 2)
    assert search_fulltext(engine, "copper") == []

    # And the next try, without the fault, makes the change.
    monkeypatch.undo()
    assert migrate_search_index(engine) == MIGRATED
    assert [hit["item_id"] for hit in search_fulltext(engine, "falcons")] == [1]
    _index_is_sound(engine)
    engine.dispose()


def test_an_index_that_does_not_cover_every_text_is_not_accepted(tmp_path: Path, monkeypatch) -> None:
    engine = _legacy_engine(tmp_path)
    # A "rebuild" that builds nothing leaves an index with no entries for three stored texts.
    monkeypatch.setattr(search_index_mod, "REBUILD_SQL", "SELECT 1")
    assert migrate_search_index(engine) == FAILED
    assert "content_fts_content" in _tables(engine)
    engine.dispose()


# --- giving the space back -------------------------------------------------------------------------------

def test_compacting_after_the_change_makes_the_file_smaller(tmp_path: Path) -> None:
    engine = _legacy_engine(tmp_path, filler=60)
    db = tmp_path / "old.db"
    assert migrate_search_index(engine) == MIGRATED
    engine.dispose()
    sqlite3.connect(db).execute("PRAGMA wal_checkpoint(TRUNCATE)").connection.close()
    before = db.stat().st_size

    assert compact_database(db) is True

    assert db.stat().st_size < before * 0.8
    again = create_db_engine(db)
    assert [hit["item_id"] for hit in search_fulltext(again, "heron")] == [1]
    _index_is_sound(again)
    again.dispose()


def test_compacting_is_skipped_when_the_disk_is_nearly_full(tmp_path: Path, monkeypatch, caplog) -> None:
    engine = _legacy_engine(tmp_path)
    engine.dispose()
    db = tmp_path / "old.db"
    size = db.stat().st_size
    monkeypatch.setattr(search_index_mod, "_free_bytes", lambda _folder: 2 * size - 1)
    assert compact_database(db) is False
    assert any("not compacted" in r.getMessage() for r in caplog.records)
    assert compact_database(tmp_path / "absent.db") is False


# --- a service start on a database of the earlier form ----------------------------------------------------

def test_a_start_changes_an_older_database_after_its_safety_copy(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    settings.data_dir.mkdir(parents=True)
    engine = _legacy_engine(settings.data_dir, name=settings.db_path.name)
    before = _answers(engine)
    engine.dispose()

    app = create_app(settings, skip_startup_embed=True)
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        assert "content_fts_content" not in _tables(app.state.engine)
        assert _answers(app.state.engine) == before
    steps = [name for name, _ in app.state.startup_timer.steps]
    assert steps.index("writing a safety copy") < steps.index("storing each article text once")
    assert "giving free space back to the disk" in steps
    assert ready_version(settings.data_dir) == __version__

    # The safety copy holds the database as it was before the change.
    from spyglass_service.backup import list_backups, opened_backup

    with opened_backup(list_backups(settings.backups_dir)[-1]) as plain:
        connection = sqlite3.connect(plain)
        try:
            names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
        finally:
            connection.close()
    assert "content_fts_content" in names


def test_a_start_whose_change_fails_stays_a_first_start(tmp_path: Path, monkeypatch) -> None:
    """The next start then tries again behind the starting page, after a new safety copy."""
    settings = make_settings(tmp_path)
    settings.data_dir.mkdir(parents=True)
    _legacy_engine(settings.data_dir, name=settings.db_path.name).dispose()
    monkeypatch.setattr(search_index_mod, "REBUILD_SQL", "INSERT INTO no_such_table VALUES (1)")

    app = create_app(settings, skip_startup_embed=True)
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"  # the service still runs
        assert "content_fts_content" in _tables(app.state.engine)
    assert "giving free space back to the disk" not in [n for n, _ in app.state.startup_timer.steps]
    assert ready_version(settings.data_dir) is None


def test_a_start_on_a_new_folder_has_nothing_to_change(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    app = create_app(settings, skip_startup_embed=True)
    with TestClient(app):
        assert "content_fts_content" not in _tables(app.state.engine)
    assert "giving free space back to the disk" not in [n for n, _ in app.state.startup_timer.steps]
    assert ready_version(settings.data_dir) == __version__
