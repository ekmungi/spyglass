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
