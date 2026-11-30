"""Tests for loading the stored search vectors when they are first needed, exactly once."""

import logging
import threading
import time
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from sqlmodel import Session

from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.embeddings import EmbeddingIndex
from spyglass_service.mcp_server import ServiceState
from spyglass_service.models import Embedding


def make_settings(tmp_path: Path) -> Settings:
    """Settings pointing all writable paths into the test's temp directory."""
    return Settings(_env_file=None, data_dir=tmp_path / "data")


class CountingIndex(EmbeddingIndex):
    """An index that counts its loads and can make a load slow."""

    def __init__(self, delay: float = 0.0) -> None:
        super().__init__(embed_fn=lambda texts: np.empty((0, 3)), model="fake", dim=3)
        self.loads = 0
        self.delay = delay

    def load_from_db(self, engine) -> int:
        self.loads += 1
        time.sleep(self.delay)
        return super().load_from_db(engine)


def _engine_with_vectors(tmp_path: Path, item_ids: list[int]):
    """A database with the service's tables and one stored vector for each id."""
    engine = create_db_engine(tmp_path / "spy.db")
    init_db(engine)
    row = np.array([1.0, 0.0, 0.0], dtype=np.float32).tobytes()
    with Session(engine) as session:
        session.add_all(Embedding(item_id=i, vector=row, model="fake", dim=3) for i in item_ids)
        session.commit()
    return engine


def test_the_first_use_loads_the_stored_vectors(tmp_path: Path) -> None:
    engine = _engine_with_vectors(tmp_path, [1, 2, 3])
    index = CountingIndex()
    state = ServiceState(settings=make_settings(tmp_path), engine=engine, index=index)
    assert index.loads == 0  # building the state loads nothing

    assert state.ensure_index() is index
    assert index.loads == 1
    assert index.has(1) and index.has(3)
    engine.dispose()


def test_later_uses_do_not_load_again(tmp_path: Path) -> None:
    engine = _engine_with_vectors(tmp_path, [1])
    index = CountingIndex()
    state = ServiceState(settings=make_settings(tmp_path), engine=engine, index=index)
    for _ in range(5):
        state.ensure_index()
    assert index.loads == 1
    engine.dispose()


def test_parts_that_ask_at_the_same_moment_cause_one_load(tmp_path: Path) -> None:
    engine = _engine_with_vectors(tmp_path, [1, 2])
    index = CountingIndex(delay=0.3)
    state = ServiceState(settings=make_settings(tmp_path), engine=engine, index=index)
    seen: list[bool] = []

    def ask() -> None:
        # Whoever asks gets an index that already holds the stored vectors.
        seen.append(state.ensure_index().has(2))

    threads = [threading.Thread(target=ask) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert index.loads == 1
    assert seen == [True] * 8
    engine.dispose()


def test_an_index_built_on_first_use_is_loaded_too(tmp_path: Path) -> None:
    """No index is handed in: the state builds the real one (its model is faked in the tests)."""
    from spyglass_service.embeddings import ARCTIC_DIM, ARCTIC_MODEL

    engine = create_db_engine(tmp_path / "spy.db")
    init_db(engine)
    with Session(engine) as session:
        session.add(Embedding(item_id=9, model=ARCTIC_MODEL, dim=ARCTIC_DIM,
                              vector=np.ones(ARCTIC_DIM, dtype=np.float32).tobytes()))
        session.commit()
    state = ServiceState(settings=make_settings(tmp_path), engine=engine)
    assert state.ensure_index().has(9)
    engine.dispose()


def test_a_load_that_fails_is_logged_and_tried_again(tmp_path: Path, caplog) -> None:
    """A database without its tables (or a damaged one) must not break whoever asks for the index."""
    engine = create_db_engine(tmp_path / "empty.db")
    index = CountingIndex()
    state = ServiceState(settings=make_settings(tmp_path), engine=engine, index=index)
    with caplog.at_level(logging.WARNING):
        assert state.ensure_index() is index
        assert state.ensure_index() is index
    assert index.loads == 2  # tried again on the next use
    warnings = [r for r in caplog.records if "search vectors" in r.getMessage()]
    assert len(warnings) == 1  # said once, not on every use

    init_db(engine)
    row = np.array([1.0, 0.0, 0.0], dtype=np.float32).tobytes()
    with Session(engine) as session:
        session.add(Embedding(item_id=4, vector=row, model="fake", dim=3))
        session.commit()
    assert state.ensure_index().has(4)
    assert index.loads == 3
    state.ensure_index()
    assert index.loads == 3
    engine.dispose()


def test_a_state_without_a_database_loads_nothing(tmp_path: Path) -> None:
    index = CountingIndex()
    state = ServiceState(settings=make_settings(tmp_path), engine=None, index=index)
    assert state.ensure_index() is index
    assert index.loads == 0


def test_a_start_loads_the_vectors_as_its_last_step(tmp_path: Path) -> None:
    index = CountingIndex()
    app = create_app(make_settings(tmp_path), index=index, skip_startup_embed=True)
    with TestClient(app):
        pass
    assert index.loads == 1
    assert [name for name, _ in app.state.startup_timer.steps][-1] == "loading the search vectors"
