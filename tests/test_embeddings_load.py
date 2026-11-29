"""Loading the stored vectors at a service start: the time it takes and what it keeps.

The service loads every stored vector before it accepts a request. With many stored vectors the
load took over a minute, so a reader who opened the page after a start found nothing there.
"""

import time

import numpy as np
from sqlmodel import Session

from spyglass_service.db import create_db_engine, init_db
from spyglass_service.embeddings import ARCTIC_DIM, EmbeddingIndex
from spyglass_service.models import Embedding

# About as many vectors as a data folder holds after half a year of daily use.
MANY = 12_000
# Loading them one stack at a time takes tens of seconds; loading them together takes well under one.
LOAD_LIMIT_S = 5.0


def _index(dim: int = 3) -> EmbeddingIndex:
    """An index whose embed function is never called by a load."""
    return EmbeddingIndex(embed_fn=lambda texts: np.empty((0, dim)), model="fake", dim=dim)


def _engine(tmp_path):
    """An empty database with the service's tables."""
    engine = create_db_engine(tmp_path / "spy.db")
    init_db(engine)
    return engine


def _vector(dim: int, *values: float) -> bytes:
    """A stored vector of `dim` numbers that starts with `values`."""
    row = np.zeros(dim, dtype=np.float32)
    row[: len(values)] = values
    return row.tobytes()


def _store(engine, rows: list[tuple[int, bytes]], dim: int = 3) -> None:
    """Store one vector for each (item id, vector) pair."""
    with Session(engine) as session:
        session.add_all(Embedding(item_id=item_id, vector=vector, model="fake", dim=dim)
                        for item_id, vector in rows)
        session.commit()


def test_loading_many_stored_vectors_takes_seconds_not_minutes(tmp_path):
    engine = _engine(tmp_path)
    one = _vector(ARCTIC_DIM, 1.0)
    _store(engine, [(item_id, one) for item_id in range(1, MANY + 1)], dim=ARCTIC_DIM)
    index = _index(ARCTIC_DIM)

    began = time.perf_counter()
    loaded = index.load_from_db(engine)
    took = time.perf_counter() - began

    assert loaded == MANY
    assert index.has(1) and index.has(MANY)
    assert took < LOAD_LIMIT_S, f"loading {MANY} vectors took {took:.1f} s"


def test_a_load_gives_each_item_its_stored_vector_in_the_stored_order(tmp_path):
    engine = _engine(tmp_path)
    _store(engine, [(7, _vector(3, 1.0)), (3, _vector(3, 0.0, 1.0)), (5, _vector(3, 0.0, 0.0, 1.0))])
    index = _index()

    assert index.load_from_db(engine) == 3

    found, matrix = index.matrix_for([7, 3, 5])
    assert found == [7, 3, 5]
    assert matrix.tolist() == [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def test_a_load_keeps_what_the_index_holds_and_replaces_an_item_stored_anew(tmp_path):
    engine = _engine(tmp_path)
    _store(engine, [(1, _vector(3, 0.0, 1.0)), (2, _vector(3, 0.0, 0.0, 1.0))])
    index = _index()
    index.add(1, _vector(3, 1.0))   # an older vector of item 1, replaced by the stored one
    index.add(99, _vector(3, 1.0))  # an item that is not stored stays in the index

    index.load_from_db(engine)

    found, matrix = index.matrix_for([1, 99, 2])
    assert found == [1, 99, 2]
    assert matrix.tolist() == [[0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]


def test_a_load_of_nothing_leaves_the_index_as_it_was(tmp_path):
    engine = _engine(tmp_path)
    index = _index()
    index.add(4, _vector(3, 1.0))

    assert index.load_from_db(engine) == 0

    assert index.matrix_for([4])[1].tolist() == [[1.0, 0.0, 0.0]]


def test_a_load_reads_only_the_vectors_of_its_own_model(tmp_path):
    engine = _engine(tmp_path)
    _store(engine, [(1, _vector(3, 1.0))])
    with Session(engine) as session:
        session.add(Embedding(item_id=2, vector=_vector(3, 1.0), model="another", dim=3))
        session.commit()
    index = _index()

    assert index.load_from_db(engine) == 1
    assert index.has(1) and not index.has(2)
