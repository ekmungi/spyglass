"""Tests for the gaps an independent review found in the fast start and the search change."""

import json
import logging
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from spyglass_service import __version__
from spyglass_service import backup as backup_mod
from spyglass_service.app import create_app
from spyglass_service.backup import list_backups
from spyglass_service.config import Settings
from spyglass_service.content_store import delete_content, search_fulltext, store_fulltext
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.desktop.datadir import VERSION_FILE, ready_version
from spyglass_service.embeddings import EmbeddingIndex
from spyglass_service.mcp_server import ServiceState
from spyglass_service.models import Embedding, Item
from spyglass_service.startup_gate import guard_writes, refused_write_response
from spyglass_service.startup_state import Phase, StartupState

WAIT_S = 20.0


def make_settings(tmp_path: Path) -> Settings:
    """Settings pointing all writable paths into the test's temp directory."""
    return Settings(_env_file=None, data_dir=tmp_path / "data")


def _wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + WAIT_S
    while not condition():
        assert time.monotonic() < deadline, "the background start did not get there in time"
        time.sleep(0.02)


def _completed_start(settings: Settings) -> None:
    with TestClient(create_app(settings, skip_startup_embed=True)):
        pass
    assert ready_version(settings.data_dir) == __version__


def _legacy_database(path: Path, texts: dict[int, str]) -> None:
    """A database as an earlier version left it: the search keeps its own copy of each text."""
    engine = create_db_engine(path)
    init_db(engine)
    with Session(engine) as session:
        session.add_all(Item(id=i, source="rss", external_id=f"x{i}", title=f"Story {i}",
                             url=f"https://x.test/{i}") for i in texts)
        session.commit()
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
    engine.dispose()


def _tables(db: Path) -> set[str]:
    connection = sqlite3.connect(db)
    try:
        return {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    finally:
        connection.close()


# --- 1. a database the check found damaged stays read-only -----------------------------------------

def test_the_damaged_state_is_read_only_for_every_connection(tmp_path: Path) -> None:
    state = StartupState()
    engine = create_db_engine(tmp_path / "d.db")
    with Session(engine) as session:
        session.exec(text("CREATE TABLE note (body TEXT)"))
        session.commit()
    guard_writes(engine, state)
    state.phase = Phase.DAMAGED
    assert state.read_only
    with Session(engine) as session:
        assert session.exec(text("SELECT COUNT(*) FROM note")).one()[0] == 0
        with pytest.raises(OperationalError) as refused:
            session.exec(text("INSERT INTO note VALUES ('into a damaged file')"))
    notice = refused_write_response(state, refused.value)
    assert notice is not None
    assert notice.status_code == 409
    assert json.loads(notice.body)["detail"] == "database degraded; restore from a backup"
    engine.dispose()


def test_a_check_that_fails_leaves_the_database_closed_to_writes(tmp_path: Path, monkeypatch) -> None:
    """The check can fail on a file that still opens. Nothing may write into it afterwards."""
    from spyglass_service import app as app_module

    settings = make_settings(tmp_path)
    _completed_start(settings)
    monkeypatch.setattr(app_module, "check_db_integrity", lambda engine: False)
    app = create_app(settings, skip_startup_embed=True, background_startup=True)

    @app.post("/api/test-write")
    def write() -> dict:
        with Session(app.state.engine) as session:
            session.exec(text("DELETE FROM runlog"))
            session.commit()
        return {"wrote": True}

    with TestClient(app) as client:
        _wait_until(lambda: app.state.startup.phase is Phase.DAMAGED)
        assert client.get("/api/health").json()["status"] == "degraded"
        with Session(app.state.engine) as session:
            with pytest.raises(OperationalError, match="readonly database"):
                session.exec(text("DELETE FROM runlog"))
        refused = client.post("/api/test-write")
        assert refused.status_code == 409
        assert refused.json()["detail"] == "database degraded; restore from a backup"
        assert client.get("/api/cards").status_code == 200  # reading still works


# --- 2. a start that is ready stays ready ------------------------------------------------------------

class BrokenLoadIndex(EmbeddingIndex):
    """An index whose load of the stored vectors raises something other than a database error."""

    def __init__(self) -> None:
        super().__init__(embed_fn=lambda texts: np.empty((0, 3)), model="fake", dim=3)

    def load_from_db(self, engine) -> int:
        raise ValueError("a stored vector has the wrong length")


def test_a_malformed_stored_vector_does_not_undo_a_start_that_is_ready(tmp_path: Path, caplog) -> None:
    settings = make_settings(tmp_path)
    app = create_app(settings, index=BrokenLoadIndex(), skip_startup_embed=True,
                     background_startup=True)
    with caplog.at_level(logging.WARNING):
        with TestClient(app) as client:
            _wait_until(lambda: any(n == "loading the search vectors"
                                    for n, _ in app.state.startup_timer.steps))
            assert app.state.startup.phase is Phase.READY
            assert "phase" not in client.get("/api/health").json()
            assert client.get("/api/cards").status_code == 200
    assert any("search vectors" in r.getMessage() for r in caplog.records)
    assert ready_version(settings.data_dir) == __version__


def test_any_failure_of_the_vector_load_is_logged_once_and_tried_again(tmp_path: Path, caplog) -> None:
    engine = create_db_engine(tmp_path / "v.db")
    init_db(engine)
    index = BrokenLoadIndex()
    state = ServiceState(settings=make_settings(tmp_path), engine=engine, index=index)
    with caplog.at_level(logging.WARNING):
        assert state.ensure_index() is index
        assert state.ensure_index() is index
    assert len([r for r in caplog.records if "search vectors" in r.getMessage()]) == 1
    engine.dispose()


def test_a_stored_vector_of_the_wrong_length_does_not_break_a_start(tmp_path: Path) -> None:
    """The real index, with a real malformed row: the service must still become ready."""
    from spyglass_service.embeddings import ARCTIC_DIM, ARCTIC_MODEL

    settings = make_settings(tmp_path)
    _completed_start(settings)
    engine = create_db_engine(settings.db_path)
    with Session(engine) as session:
        session.add(Embedding(item_id=1, model=ARCTIC_MODEL, dim=ARCTIC_DIM,
                              vector=np.ones(5, dtype=np.float32).tobytes()))
        session.commit()
    engine.dispose()
    app = create_app(settings, skip_startup_embed=True, background_startup=True)
    with TestClient(app) as client:
        _wait_until(lambda: any(n == "loading the search vectors"
                                for n, _ in app.state.startup_timer.steps))
        assert app.state.startup.phase is Phase.READY
        assert "phase" not in client.get("/api/health").json()


# --- 3. the search is never changed without a safety copy from this very start -------------------------

TEXTS = {1: "The heron stood in the shallow water.", 2: "A keeper wrote about copper lamps."}


def test_the_search_is_not_changed_when_the_safety_copy_could_not_be_written(
        tmp_path: Path, monkeypatch) -> None:
    settings = make_settings(tmp_path)
    settings.data_dir.mkdir(parents=True)
    _legacy_database(settings.db_path, TEXTS)
    monkeypatch.setattr(backup_mod, "_free_bytes", lambda _folder: 0)  # every copy is skipped

    app = create_app(settings, skip_startup_embed=True)
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"  # the service still runs
        assert [hit["item_id"] for hit in search_fulltext(app.state.engine, "heron")] == [1]
    assert "content_fts_content" in _tables(settings.db_path)  # the earlier form is untouched
    assert list_backups(settings.backups_dir) == []
    steps = [name for name, _ in app.state.startup_timer.steps]
    assert "storing each article text once" not in steps
    assert ready_version(settings.data_dir) is None  # the next start tries again as a first start


def test_an_older_database_under_a_ready_note_gets_a_copy_before_the_change(tmp_path: Path) -> None:
    """A copy from before the update was restored: the start is a normal one, a recent copy exists,
    and still the search must not be changed before a copy of this very database is written."""
    settings = make_settings(tmp_path)
    _completed_start(settings)
    assert len(list_backups(settings.backups_dir)) == 1  # a recent copy, so none would be due
    for leftover in settings.db_path.parent.glob(settings.db_path.name + "*"):
        leftover.unlink()
    _legacy_database(settings.db_path, TEXTS)

    app = create_app(settings, skip_startup_embed=True)
    with TestClient(app):
        assert "content_fts_content" not in _tables(settings.db_path)
        assert [hit["item_id"] for hit in search_fulltext(app.state.engine, "copper")] == [2]
    copies = list_backups(settings.backups_dir)
    assert len(copies) == 2
    with backup_mod.opened_backup(copies[-1]) as plain:
        assert "content_fts_content" in _tables(plain)  # the copy holds the state before the change


# --- 4. stored texts without a search table get a full index -------------------------------------------

def test_a_missing_search_table_is_built_from_the_stored_texts(tmp_path: Path) -> None:
    engine = create_db_engine(tmp_path / "m.db")
    init_db(engine)
    with Session(engine) as session:
        session.add_all(Item(id=i, source="rss", external_id=f"x{i}", title="T",
                             url=f"https://x.test/{i}") for i in TEXTS)
        session.commit()
    for item_id, body in TEXTS.items():
        store_fulltext(engine, item_id=item_id, markdown=body)
    with engine.begin() as conn:  # the search table is lost; the texts are still stored
        for trigger in ("stored", "removed", "changed"):
            conn.execute(text(f"DROP TRIGGER content_fts_{trigger}"))
        conn.execute(text("DROP TABLE content_fts"))

    init_db(engine)

    assert [hit["item_id"] for hit in search_fulltext(engine, "heron")] == [1]
    store_fulltext(engine, item_id=1, markdown="Now about otters.")  # used to fail on a hollow index
    delete_content(engine, 2)
    assert [hit["item_id"] for hit in search_fulltext(engine, "otters")] == [1]
    assert search_fulltext(engine, "copper") == []
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO content_fts(content_fts, rank) VALUES ('integrity-check', 1)"))
    engine.dispose()


# --- 5. a restored copy is not rewritten before the check ------------------------------------------------

def _journal_bytes(db: Path) -> bytes:
    """The two bytes of the file header that say how the database keeps its journal."""
    with db.open("rb") as raw:
        raw.seek(18)
        return raw.read(2)


def test_a_restored_copy_keeps_its_header_until_the_check_has_passed(tmp_path: Path, monkeypatch) -> None:
    """An unpacked safety copy keeps its journal the plain way. Opening it used to switch it over
    at once, which rewrites the file's first page before the damage check has looked at it."""
    from spyglass_service import app as app_module

    settings = make_settings(tmp_path)
    _completed_start(settings)
    copy = list_backups(settings.backups_dir)[-1]
    for leftover in settings.db_path.parent.glob(settings.db_path.name + "*"):
        leftover.unlink()
    with backup_mod.opened_backup(copy) as plain:
        settings.db_path.write_bytes(plain.read_bytes())
    before = _journal_bytes(settings.db_path)
    assert before == b"\x01\x01"  # the plain way

    release = threading.Event()
    entered = threading.Event()
    seen: list[bytes] = []
    real_check = app_module.check_db_integrity

    def held(engine) -> bool:
        entered.set()
        assert release.wait(WAIT_S)
        ok = real_check(engine)
        seen.append(_journal_bytes(settings.db_path))  # right after the check, before any step
        return ok

    monkeypatch.setattr(app_module, "check_db_integrity", held)
    app = create_app(settings, skip_startup_embed=True, background_startup=True)
    try:
        with TestClient(app) as client:
            _wait_until(entered.is_set)
            assert client.get("/api/cards").status_code == 200  # a read opens a connection
            assert _journal_bytes(settings.db_path) == before
            release.set()
            _wait_until(lambda: "phase" not in client.get("/api/health").json())
            _wait_until(lambda: any(n == "starting the background work"
                                    for n, _ in app.state.startup_timer.steps))
        assert seen == [before]
        assert _journal_bytes(settings.db_path) == b"\x02\x02"  # switched over once writes were allowed
    finally:
        release.set()


def test_a_connection_does_not_set_the_journal_way_again_when_it_is_set(tmp_path: Path) -> None:
    db = tmp_path / "w.db"
    engine = create_db_engine(db)
    with Session(engine) as session:
        session.exec(text("CREATE TABLE note (body TEXT)"))
        session.commit()
    engine.dispose()
    assert _journal_bytes(db) == b"\x02\x02"
    stamp = db.stat().st_mtime_ns
    again = create_db_engine(db)
    with Session(again) as session:
        assert session.exec(text("PRAGMA journal_mode")).one()[0] == "wal"
    again.dispose()
    assert db.stat().st_mtime_ns == stamp  # opening it wrote nothing


# --- 6. a first start is told by the database file too ---------------------------------------------------

def test_an_empty_database_file_under_a_ready_note_is_a_first_start(tmp_path: Path, monkeypatch) -> None:
    from spyglass_service import app as app_module

    settings = make_settings(tmp_path)
    settings.data_dir.mkdir(parents=True)
    (settings.data_dir / VERSION_FILE).write_text(
        json.dumps({"written_by": __version__, "ready_with": __version__}), encoding="utf-8")
    settings.db_path.write_bytes(b"")

    release = threading.Event()
    entered = threading.Event()
    real_check = app_module.check_db_integrity

    def held(engine) -> bool:
        entered.set()
        assert release.wait(WAIT_S)
        return real_check(engine)

    monkeypatch.setattr(app_module, "check_db_integrity", held)
    app = create_app(settings, skip_startup_embed=True, background_startup=True)
    try:
        with TestClient(app) as client:
            _wait_until(entered.is_set)
            assert client.get("/api/health").json()["phase"] == "starting"
            release.set()
            _wait_until(lambda: "phase" not in client.get("/api/health").json())
            assert client.get("/api/cards").status_code == 200
    finally:
        release.set()


# --- 7. a safety copy is on the disk before it gets its name ----------------------------------------------

def test_a_copy_is_forced_to_the_disk_before_it_gets_its_final_name(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "spyglass.db"
    engine = create_db_engine(db)
    init_db(engine)
    engine.dispose()
    order: list[str] = []
    real_fsync, real_replace = backup_mod.os.fsync, backup_mod.os.replace
    monkeypatch.setattr(backup_mod.os, "fsync", lambda fd: (order.append("fsync"), real_fsync(fd))[1])
    monkeypatch.setattr(backup_mod.os, "replace",
                        lambda a, b: (order.append("replace"), real_replace(a, b))[1])
    assert backup_mod.backup_db(db, backups_dir=tmp_path / "b") is not None
    assert order == ["fsync", "replace"]
