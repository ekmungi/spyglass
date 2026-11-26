"""The database part of a reset: one transaction that either empties everything on the list or nothing."""

from sqlalchemy import Engine, bindparam, text

from spyglass_service.radar.data_reset.plan import (
    DATA_TABLES,
    DOCUMENT_TABLE,
    ENGINES_DOCUMENT,
    ID_DOCUMENTS,
    KEPT_BY_DATA_RESET,
    ONE_TIME_MARKERS,
    SEARCH_INDEXES,
    UPGRADE_DOCUMENT,
)
from spyglass_service.radar.models import RadarDoc, dumps, utcnow


def empty_database(engine: Engine, scope: str) -> None:
    """Empty the tables of `scope` in one transaction; any failure undoes all of it.

    "data" empties the data tables and every document except the engine list and the id counters;
    "everything" also empties the tables that "data" keeps and the engine list. The run-log rows that
    mark a one-time step as done stay. The marker of the upgrade step is written again, so that an
    emptied folder is never given the old built-in profile and sources at the next start.

    Raises:
        Exception: Whatever the database raised; nothing was changed in that case.
    """
    tables = DATA_TABLES + (KEPT_BY_DATA_RESET if scope == "everything" else ())
    kept_documents = ID_DOCUMENTS + (() if scope == "everything" else (ENGINES_DOCUMENT,))
    # The names come from the lists in plan.py, never from a request, so they are quoted and joined.
    with engine.begin() as conn:
        for name in SEARCH_INDEXES:
            conn.execute(text(f'DELETE FROM "{name}"'))
        for name in tables:
            if name == "runlog":
                conn.execute(text('DELETE FROM "runlog" WHERE source NOT IN :markers')
                             .bindparams(bindparam("markers", expanding=True)), {"markers": list(ONE_TIME_MARKERS)})
            else:
                conn.execute(text(f'DELETE FROM "{name}"'))
        conn.execute(text(f'DELETE FROM "{DOCUMENT_TABLE}" WHERE key NOT IN :kept')
                     .bindparams(bindparam("kept", expanding=True)), {"kept": list(kept_documents)})
        conn.execute(RadarDoc.__table__.insert().values(
            key=UPGRADE_DOCUMENT, body=dumps({"new_folder": True, "ran_at": utcnow().isoformat()}),
            updated_at=utcnow()))
