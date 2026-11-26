"""A database made before the page agents opens, gains the agent column and the two new tables."""

import sqlite3
from pathlib import Path

from sqlalchemy import inspect

from spyglass_service.db import create_db_engine, init_db


def test_an_older_database_gains_the_agent_column_and_keeps_its_conversations(tmp_path: Path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE assistthread (id INTEGER PRIMARY KEY, item_id INTEGER, "
                     "brief_day VARCHAR, title VARCHAR NOT NULL, engine VARCHAR, model VARCHAR, "
                     "external_session VARCHAR, created_at DATETIME NOT NULL, "
                     "updated_at DATETIME NOT NULL)")
        conn.execute("INSERT INTO assistthread (id, title, created_at, updated_at) "
                     "VALUES (1, 'About the feed', '2026-11-01 10:00:00', '2026-11-01 10:00:00')")
    engine = create_db_engine(path)
    try:
        init_db(engine)
        columns = {c["name"] for c in inspect(engine).get_columns("assistthread")}
        tables = set(inspect(engine).get_table_names())
        assert {"agent", "agent_level"} <= columns
        assert {"agentproposal", "agentmessagedetail"} <= tables
        with engine.connect() as conn:
            rows = conn.exec_driver_sql("SELECT id, agent, agent_level FROM assistthread").fetchall()
        assert rows == [(1, None, 0)]
        init_db(engine)  # a second start changes nothing
    finally:
        engine.dispose()


def test_tables_made_by_an_earlier_build_of_this_release_gain_the_new_columns(tmp_path: Path):
    path = tmp_path / "branch.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE assistthread (id INTEGER PRIMARY KEY, item_id INTEGER, "
                     "brief_day VARCHAR, agent VARCHAR, agent_level INTEGER NOT NULL DEFAULT 0, "
                     "title VARCHAR NOT NULL, engine VARCHAR, model VARCHAR, "
                     "external_session VARCHAR, created_at DATETIME NOT NULL, "
                     "updated_at DATETIME NOT NULL)")
        conn.execute("CREATE TABLE agentproposal (id INTEGER PRIMARY KEY, thread_id INTEGER NOT NULL, "
                     "message_id INTEGER, agent VARCHAR NOT NULL, intro VARCHAR NOT NULL, "
                     "button VARCHAR NOT NULL, groups VARCHAR NOT NULL, applied BOOLEAN NOT NULL, "
                     "applied_at DATETIME, selected VARCHAR NOT NULL, applied_steps VARCHAR NOT NULL, "
                     "applied_message VARCHAR NOT NULL, created_at DATETIME NOT NULL)")
    engine = create_db_engine(path)
    try:
        init_db(engine)
        assert "agent_token" in {c["name"] for c in inspect(engine).get_columns("assistthread")}
        assert "thread_token" in {c["name"] for c in inspect(engine).get_columns("agentproposal")}
    finally:
        engine.dispose()
