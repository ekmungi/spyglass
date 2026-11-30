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
from spyglass_service.search_index import REBUILD_SQL, TABLE as STORED_TEXT_SEARCH, is_external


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
        # The search over stored text reads its text from the `content` table and is emptied with
        # it, row by row, by the rules inside the database. Emptying it here as well would remove
        # each entry twice, which damages the index. A database still in the earlier form has its
        # search emptied here, as before.
        stored_text_follows = is_external(conn)
        for name in SEARCH_INDEXES:
            if name == STORED_TEXT_SEARCH and stored_text_follows:
                continue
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
        if stored_text_follows:
            # Built anew from the now empty table, so the index is certain to hold nothing.
            conn.execute(text(REBUILD_SQL))
