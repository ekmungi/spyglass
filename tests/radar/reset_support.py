"""Shared set-up for the tests of the two resets in Settings: a running app, a little of everything, and counts.

Nothing here touches the real data folders or the real key store: the app runs on a scratch folder and
the shared fixture swaps the operating system's key store for an in-memory one. (No tests live here.)
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import keyring
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import SQLModel

from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.radar.models import dumps

from .profile_support import SAMPLE_PROFILE

SERVICE = "spy-test"
OTHER_SERVICE = "spyglass"
ENV_NAMES = ("OPENROUTER_API_KEY", "SPYGLASS_OPENROUTER_API_KEY", "ANTHROPIC_API_KEY",
             "SPYGLASS_ANTHROPIC_API_KEY", "OPENAI_API_KEY", "SPYGLASS_OPENAI_API_KEY",
             "GEMINI_API_KEY", "SPYGLASS_GEMINI_API_KEY", "GOOGLE_API_KEY", "SLACK_BOT_TOKEN",
             "SPYGLASS_SLACK_BOT_TOKEN", "SLACK_APP_TOKEN", "SPYGLASS_SLACK_APP_TOKEN",
             "GMAIL_APP_PASSWORD", "SPYGLASS_GMAIL_APP_PASSWORD", "SPYGLASS_RAINDROP_TOKEN")
# What the seed puts in the key store under the service name of the app, and under another one.
OWN_KEYS = ("gemini", "anthropic", "custom-lab", "connector:slack_bot_token")
OTHER_KEY = ("gemini", "someone-else's-synthetic-key")
# A radar document that the seed writes, by key.
DOCS = ("profile", "engines", "tracks", "projects", "papers:q", "assist_summary:1", "filing_run",
        "gmail_seen", "slack_watermark", "watch_sweep", "watch_group_order", "watch_name_classes",
        "agents:last_conversation_id", "agents:last_proposal_id", "upgrade_070")
# RunLog rows that record a one-time step as done; a reset keeps them, so the step never runs again.
MARKERS = ("category_migrate_v1", "publish_day_rebucket_done")
# Files the seed writes in the data folder, and whether the first reset keeps them.
SEEDED_FILES = {
    "reader.db": False, "radar-last-cycle.json": False, "preferences.md": False,
    "media/from_you/7.png": False, "img_cache/a.bin": False, "pdf_cache/7.pdf": False,
    "import_staging/token.json": False, "agent_attachments/3/names.json": False,
    "agent_attachments/.next_id": True, "settings.json": True, "models/arctic/model.onnx": True,
    "backups/spyglass-20260101-010101.db": True, "desktop.instance": True,
}


@dataclass
class Rig:
    """A running app on a scratch folder."""

    client: TestClient
    settings: Settings
    data: Path

    @property
    def engine(self):
        """The app's database engine."""
        return self.client.app.state.engine


@pytest.fixture
def no_keys_in_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """No engine or connector key from the environment unless a test sets one."""
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def rig(tmp_path: Path, no_keys_in_the_environment) -> Iterator[Rig]:
    """A running app (no scheduler) whose data lives in tmp_path/data."""
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False,
                        keyring_service=SERVICE)
    with TestClient(create_app(settings, skip_startup_embed=True, radar=True)) as client:
        yield Rig(client, client.app.state.settings, tmp_path / "data")


@pytest.fixture
def env_rig(tmp_path: Path, no_keys_in_the_environment, monkeypatch: pytest.MonkeyPatch) -> Iterator[Rig]:
    """A running app whose Anthropic key comes from the environment, not from the key store."""
    monkeypatch.setenv("SPYGLASS_ANTHROPIC_API_KEY", "synthetic-environment-key")
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False,
                        keyring_service=SERVICE)
    with TestClient(create_app(settings, skip_startup_embed=True, radar=True)) as client:
        yield Rig(client, client.app.state.settings, tmp_path / "data")


def _stamp() -> str:
    """The time as SQLite's text columns hold it (a raw statement gets no type conversion)."""
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")


def _dummy(column) -> object:
    """A value that fits a column, for a row that only has to exist."""
    try:
        kind = column.type.python_type
    except NotImplementedError:
        return "x"
    return {bool: False, int: 1, float: 1.0, bytes: b"x", datetime: datetime.now(UTC)}.get(kind, "x")


def seed_every_table(engine) -> list[str]:
    """One row in every table except the radar documents, and in both search indexes.

    The values are the cheapest that fit (a primary key of 1, "x" for text); only the presence of a
    row matters. Returns the table names that got one.
    """
    import spyglass_service.radar.filing_queue  # noqa: F401 -- registers its tables
    import spyglass_service.radar.filing_tables  # noqa: F401
    import spyglass_service.radar.models  # noqa: F401
    import spyglass_service.radar.usage  # noqa: F401

    names: list[str] = []
    with engine.begin() as conn:
        for table in SQLModel.metadata.sorted_tables:
            # The app's own start already filled some (the one-time category set); one row is enough.
            if table.name == "radardoc":
                continue
            names.append(table.name)
            if conn.execute(table.select().limit(1)).first() is not None:
                continue
            values = {}
            for column in table.columns:
                if column.primary_key and column.type.python_type is int:
                    values[column.name] = 1
                elif column.default is None and column.server_default is None and not column.nullable:
                    values[column.name] = _dummy(column)
            conn.execute(table.insert().values(**values))
        insert = text("INSERT INTO runlog (source, status, started_at) VALUES (:s, 'ok', :t)")
        conn.execute(insert, {"s": "radar:news", "t": _stamp()})
        for marker in MARKERS:  # the one-time steps that have run
            if not conn.execute(text("SELECT 1 FROM runlog WHERE source = :s"), {"s": marker}).first():
                conn.execute(insert, {"s": marker, "t": _stamp()})
        # The stored-text row seeded above is in the search already: the database indexes it itself.
        conn.execute(text("INSERT INTO chat_fts (body, message_id, thread_id) VALUES ('x', 1, 1)"))
    return names


def seed_docs(engine) -> None:
    """One radar document under each key the product writes, the engines one with a custom server."""
    engines = {"version": 1, "engines": {"custom-lab": {"base_url": "http://127.0.0.1:9/v1",
                                                         "label": "Lab", "enabled": True},
                                         "gemini": {"enabled": True}}}
    bodies = {"profile": SAMPLE_PROFILE, "engines": engines, "agents:last_conversation_id": 7,
              "agents:last_proposal_id": 3}
    with engine.begin() as conn:
        for key in DOCS:
            conn.execute(text("INSERT OR REPLACE INTO radardoc (key, body, updated_at) VALUES (:k, :b, :t)"),
                         {"k": key, "b": dumps(bodies.get(key, {"x": 1})), "t": _stamp()})


def seed_files(data: Path) -> None:
    """Every file and folder in SEEDED_FILES, each holding a few bytes."""
    for name in SEEDED_FILES:
        path = data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"synthetic")


def seed_keys() -> None:
    """The keys of this app's service name and one of another service, in the key store."""
    for name in OWN_KEYS:
        keyring.set_password(SERVICE, name, f"synthetic-{name}")
    keyring.set_password(OTHER_SERVICE, *OTHER_KEY)
    keyring.set_password(SERVICE, "not-ours-by-name", "synthetic-unlisted")


def seed_everything(rig: Rig) -> list[str]:
    """A little of everything: rows, documents, files, keys and a saved settings file."""
    names = seed_every_table(rig.engine)
    seed_docs(rig.engine)
    seed_files(rig.data)
    seed_keys()
    (rig.data / "settings.json").write_text('{"radar_brief_time": "05:15"}', encoding="utf-8")
    rig.settings.radar_brief_time = "05:15"
    return names


def table_counts(engine) -> dict[str, int]:
    """The number of rows in every table and both search indexes."""
    counts: dict[str, int] = {}
    with engine.connect() as conn:
        for name in [t.name for t in SQLModel.metadata.sorted_tables] + ["content_fts", "chat_fts"]:
            counts[name] = conn.execute(text(f'SELECT COUNT(*) FROM "{name}"')).scalar_one()
    return counts


def counts_left(engine) -> dict[str, int]:
    """The tables that still hold rows, with their counts."""
    return {name: count for name, count in table_counts(engine).items() if count}


def run_log_sources(engine) -> set[str]:
    """The sources of the run-log rows that exist."""
    with engine.connect() as conn:
        return {row[0] for row in conn.execute(text("SELECT source FROM runlog"))}


def doc_keys(engine) -> set[str]:
    """The keys of the radar documents that exist."""
    with engine.connect() as conn:
        return {row[0] for row in conn.execute(text("SELECT key FROM radardoc"))}


def present_files(data: Path) -> set[str]:
    """The seeded files and folders that still exist."""
    return {name for name in SEEDED_FILES if (data / name).exists()}


def reset(rig: Rig, scope: str, confirm: str | None = None, **headers):
    """POST the reset the way the page does: JSON, with the confirm word equal to the scope."""
    body = {"scope": scope, "confirm": scope if confirm is None else confirm}
    return rig.client.post("/api/radar/reset", json=body, headers=headers)
