"""The full-text search over stored article text: its form, its upkeep and its one-time change.

The search (SQLite's FTS5) used to keep its own copy of every article text beside the copy in the
`content` table, so each text was stored twice. In the present form the search stores only its
word index and reads the text from `content`. Three rules inside the database (triggers) keep
the index in step whenever a row of `content` is added, changed or removed, so no code has to
remember to update the search.

`migrate_search_index` changes a database of the earlier form once; `compact_database` then
hands the freed space back to the disk.

Two things a writer must never do, because either leaves an index that disagrees with the texts:
write to the search table itself, and replace a row of `content` in one statement (`INSERT OR
REPLACE`, an upsert), which removes the old row without running the rule for a removed text.
Change the row, or delete it and insert it, as `content_store` does.
"""

import logging
import shutil
import sqlite3
from pathlib import Path

from sqlalchemy import Connection, Engine, text

logger = logging.getLogger(__name__)

TABLE = "content_fts"
# The search table in its present form. Its columns carry the names of the `content` columns it
# reads (`content=`), and its row ids are the ids of those rows (`content_rowid=`).
CREATE_SQL = (
    f"CREATE VIRTUAL TABLE IF NOT EXISTS {TABLE} USING fts5("
    "markdown, item_id UNINDEXED, content='content', content_rowid='id')"
)
# What marks the present form in the table's stored definition.
_EXTERNAL_MARK = "content='content'"
# One rule each for a stored, a removed and a changed text. Removing an entry hands the index the
# text exactly as it was stored, which is why this lives in the database and not in the code.
TRIGGER_SQL = (
    f"""CREATE TRIGGER IF NOT EXISTS {TABLE}_stored AFTER INSERT ON content BEGIN
        INSERT INTO {TABLE}(rowid, markdown, item_id) VALUES (new.id, new.markdown, new.item_id);
    END""",
    f"""CREATE TRIGGER IF NOT EXISTS {TABLE}_removed AFTER DELETE ON content BEGIN
        INSERT INTO {TABLE}({TABLE}, rowid, markdown, item_id)
        VALUES ('delete', old.id, old.markdown, old.item_id);
    END""",
    f"""CREATE TRIGGER IF NOT EXISTS {TABLE}_changed AFTER UPDATE OF id, markdown, item_id ON content
    BEGIN
        INSERT INTO {TABLE}({TABLE}, rowid, markdown, item_id)
        VALUES ('delete', old.id, old.markdown, old.item_id);
        INSERT INTO {TABLE}(rowid, markdown, item_id) VALUES (new.id, new.markdown, new.item_id);
    END""",
)
# Builds the whole word index anew from the texts in `content`.
REBUILD_SQL = f"INSERT INTO {TABLE}({TABLE}) VALUES ('rebuild')"
# FTS5's own check that the index agrees with the texts it reads; it raises when it does not.
_CHECK_SQL = f"INSERT INTO {TABLE}({TABLE}, rank) VALUES ('integrity-check', 1)"
# The compaction rewrites the whole file beside itself, so it needs this many times its size free.
COMPACT_FREE_FACTOR = 2
# Results of migrate_search_index.
MIGRATED = "migrated"
CURRENT = "current"
FAILED = "failed"


def _definition(run) -> str | None:
    """The stored definition of the search table; `run` executes one SQL string and returns rows."""
    row = run(f"SELECT sql FROM sqlite_master WHERE type = 'table' AND name = '{TABLE}'").fetchone()
    return row[0] if row else None


def is_external(conn: Connection) -> bool:
    """True when the search table is in the present form (the text is stored once)."""
    definition = _definition(lambda sql: conn.execute(text(sql)))
    return definition is not None and _EXTERNAL_MARK in definition


def create_search_index(conn: Connection) -> None:
    """Create the search table and its rules in a new database; leave an existing table alone.

    A database of the earlier form keeps its table here (the rules would not fit it); it is
    changed by `migrate_search_index`, after a safety copy has been written. When the table is
    created beside texts that are stored already (a search table that was lost), the index is
    built from them at once: an index without their entries would break at their next change.
    """
    existed = _definition(lambda sql: conn.execute(text(sql))) is not None
    conn.execute(text(CREATE_SQL))
    if is_external(conn):
        for trigger in TRIGGER_SQL:
            conn.execute(text(trigger))
        if not existed and conn.execute(text("SELECT 1 FROM content LIMIT 1")).first():
            conn.execute(text(REBUILD_SQL))


def needs_change(engine: Engine) -> bool:
    """True when the database holds a search table of the earlier form."""
    db_path = engine.url.database
    if not db_path or not Path(db_path).exists():
        return False
    conn = sqlite3.connect(db_path, timeout=30)
    try:
        definition = _definition(conn.execute)
        return definition is not None and _EXTERNAL_MARK not in definition
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def migrate_search_index(engine: Engine) -> str:
    """Change a search table of the earlier form into the present one. Idempotent.

    Returns MIGRATED when it changed the database, CURRENT when there was nothing to change, and
    FAILED when the change could not be made. The change is one transaction: the old table is
    dropped, the new one is created with its rules, the word index is built from the stored
    texts, and the result is checked (as many index entries as texts, and FTS5's own check).
    If any of it fails, everything is undone, the earlier search keeps working, and the next
    start tries again. Callers write a safety copy first.
    """
    db_path = engine.url.database
    if not db_path or not Path(db_path).exists():
        return CURRENT
    # A connection of its own, with explicit transactions: Python's default would end the
    # transaction at the first statement that changes the table definitions.
    conn = sqlite3.connect(db_path, isolation_level=None, timeout=30)
    try:
        definition = _definition(conn.execute)
        if definition is None or _EXTERNAL_MARK in definition:
            return CURRENT
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(f"DROP TABLE {TABLE}")
            conn.execute(CREATE_SQL)
            for trigger in TRIGGER_SQL:
                conn.execute(trigger)
            conn.execute(REBUILD_SQL)
            texts = conn.execute("SELECT COUNT(*) FROM content").fetchone()[0]
            entries = conn.execute(f"SELECT COUNT(*) FROM {TABLE}_docsize").fetchone()[0]
            if texts != entries:
                raise sqlite3.IntegrityError(
                    f"the new search index holds {entries} entries for {texts} stored texts")
            conn.execute(_CHECK_SQL)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        return MIGRATED
    except Exception:  # noqa: BLE001 -- the earlier search still works; the next start tries again
        logger.exception("The search index could not be changed to store each text once; "
                         "the earlier form stays in use")
        return FAILED
    finally:
        conn.close()


def _free_bytes(folder: Path) -> int:
    """Free bytes on the disk holding `folder` (replaced in tests)."""
    return shutil.disk_usage(folder).free


def compact_database(db_path: Path) -> bool:
    """Rewrite the database file without its empty pages, so the disk gets the space back.

    Returns True when the file was rewritten. It is skipped, with a log line, when the disk has
    less than twice the file's size free, and a failure is logged and never raised: the freed
    space is then simply reused for new stories.
    """
    if not db_path.exists():
        return False
    size = db_path.stat().st_size
    free = _free_bytes(db_path.parent)
    if free < COMPACT_FREE_FACTOR * size:
        logger.warning("The database file was not compacted: the disk has %s MB free and the "
                       "step needs about %s MB", free // 1_048_576,
                       COMPACT_FREE_FACTOR * size // 1_048_576)
        return False
    conn = sqlite3.connect(db_path, isolation_level=None, timeout=30)
    try:
        conn.execute("VACUUM")
        return True
    except sqlite3.Error:
        logger.exception("The database file could not be compacted; its free space is reused")
        return False
    finally:
        conn.close()
