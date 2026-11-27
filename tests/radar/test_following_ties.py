# ruff: noqa: F811
"""Tests for what a source is for (its areas, or general) and its kind: the two new Feed columns."""

import pytest
from sqlmodel import Session, select, text

from spyglass_service.db import create_db_engine, init_db
from spyglass_service.models import Feed
from spyglass_service.radar import source_ties as ties

from .test_assist_support import db  # noqa: F401  (a database holding the sample profile)


def _feed(engine, url="https://example.test/a.xml", **fields) -> int:
    """Store one feed row and return its id."""
    values = {"feed_url": url, "name": "Example", "kind": "rss", "added_via": "manual", **fields}
    with Session(engine) as session:
        feed = Feed(**values)
        session.add(feed)
        session.commit()
        return feed.id


def _row(engine, feed_id: int) -> Feed:
    """The stored feed row."""
    with Session(engine) as session:
        return session.get(Feed, feed_id)


def test_the_two_columns_are_added_to_an_old_feed_table(tmp_path) -> None:
    """A database made before the columns existed gets them, and keeps its rows."""
    engine = create_db_engine(tmp_path / "old.db")
    init_db(engine)
    with Session(engine) as session:
        session.exec(text("ALTER TABLE feed DROP COLUMN areas"))
        session.exec(text("ALTER TABLE feed DROP COLUMN source_kind"))
        session.exec(text("INSERT INTO feed (feed_url, name, name_overridden, kind, enabled, added_via,"
                          " search_text, created_at, updated_at) VALUES ('https://o.test/f', 'Old', 0,"
                          " 'rss', 1, 'manual', '', '2026-01-01', '2026-01-01')"))
        session.commit()
    init_db(engine)  # the next start
    with Session(engine) as session:
        feed = session.exec(select(Feed)).one()
    assert feed.name == "Old" and feed.areas is None and feed.source_kind is None
    engine.dispose()


def test_stored_value_reads_as_unassigned_general_or_a_list() -> None:
    assert ties.read_areas(None, builtin=False) == ([], False)
    assert ties.read_areas("", builtin=False) == ([], False)
    assert ties.read_areas("[]", builtin=False) == ([], False)
    assert ties.read_areas('["*"]', builtin=False) == ([], True)
    assert ties.read_areas('["a","b"]', builtin=False) == (["a", "b"], False)
    assert ties.read_areas("not json", builtin=False) == ([], False)


def test_a_built_in_source_with_null_counts_as_general_but_an_empty_list_does_not() -> None:
    assert ties.read_areas(None, builtin=True) == ([], True)
    assert ties.read_areas("[]", builtin=True) == ([], False)


def test_set_areas_stores_a_list_of_known_keys_in_the_given_order(db) -> None:
    feed_id = _feed(db)
    with Session(db) as session:
        out = ties.set_source_areas(session, feed_id, areas=["health", "models"])
    assert out.areas == '["health","models"]'
    assert ties.read_areas(_row(db, feed_id).areas, builtin=False) == (["health", "models"], False)


def test_set_areas_drops_repeats(db) -> None:
    feed_id = _feed(db)
    with Session(db) as session:
        ties.set_source_areas(session, feed_id, areas=["health", "health", "models"])
    assert _row(db, feed_id).areas == '["health","models"]'


def test_general_stores_the_star(db) -> None:
    feed_id = _feed(db)
    with Session(db) as session:
        ties.set_source_areas(session, feed_id, general=True)
    assert _row(db, feed_id).areas == '["*"]'


def test_an_empty_list_makes_a_source_unassigned_and_general_false_does_too(db) -> None:
    feed_id = _feed(db, areas='["*"]')
    with Session(db) as session:
        ties.set_source_areas(session, feed_id, general=False)
    assert _row(db, feed_id).areas == "[]"
    with Session(db) as session:
        ties.set_source_areas(session, feed_id, areas=["health"])
        ties.set_source_areas(session, feed_id, areas=[])
    assert _row(db, feed_id).areas == "[]"


def test_an_unknown_area_key_is_refused_and_nothing_changes(db) -> None:
    feed_id = _feed(db, areas='["health"]')
    with Session(db) as session, pytest.raises(ties.FollowingError, match="no area with the key nope"):
        ties.set_source_areas(session, feed_id, areas=["models", "nope"])
    assert _row(db, feed_id).areas == '["health"]'


def test_areas_together_with_general_are_refused(db) -> None:
    feed_id = _feed(db)
    with Session(db) as session, pytest.raises(ties.FollowingError, match="either"):
        ties.set_source_areas(session, feed_id, areas=["health"], general=True)
    assert _row(db, feed_id).areas is None


def test_the_star_is_not_an_area_key(db) -> None:
    feed_id = _feed(db)
    with Session(db) as session, pytest.raises(ties.FollowingError):
        ties.set_source_areas(session, feed_id, areas=["*"])


def test_an_unknown_source_is_not_found(db) -> None:
    with Session(db) as session, pytest.raises(ties.SourceNotFound):
        ties.set_source_areas(session, 999, general=True)
    with Session(db) as session, pytest.raises(ties.SourceNotFound):
        ties.set_source_kind(session, 999, "news")


@pytest.mark.parametrize("kind", ["authorities", "organisations", "research", "news", "voices"])
def test_each_of_the_five_kinds_is_accepted(db, kind) -> None:
    feed_id = _feed(db)
    with Session(db) as session:
        ties.set_source_kind(session, feed_id, kind)
    assert _row(db, feed_id).source_kind == kind


def test_a_kind_can_be_cleared_and_a_wrong_one_is_refused(db) -> None:
    feed_id = _feed(db, source_kind="news")
    with Session(db) as session:
        ties.set_source_kind(session, feed_id, None)
    assert _row(db, feed_id).source_kind is None
    with Session(db) as session, pytest.raises(ties.FollowingError, match="authorities"):
        ties.set_source_kind(session, feed_id, "video")


def test_the_words_of_the_kinds_are_the_ones_the_page_shows() -> None:
    assert ties.KIND_LABELS == {"authorities": "Authorities", "organisations": "Organisations",
                                "research": "Research", "news": "News", "voices": "Voices"}


def test_removing_an_area_strips_its_key_and_an_emptied_source_is_unassigned_not_general(db) -> None:
    only = _feed(db, "https://example.test/1", areas='["health"]')
    both = _feed(db, "https://example.test/2", areas='["health","models"]')
    star = _feed(db, "https://example.test/3", areas='["*"]')
    other = _feed(db, "https://example.test/4", areas='["models"]')
    unset = _feed(db, "https://example.test/5")
    with Session(db) as session:
        touched = ties.strip_area_from_sources(session, "health")
        session.commit()
    assert touched == 2
    assert _row(db, only).areas == "[]"
    assert _row(db, both).areas == '["models"]'
    assert _row(db, star).areas == '["*"]'
    assert _row(db, other).areas == '["models"]'
    assert _row(db, unset).areas is None


def test_validate_assignment_returns_the_stored_text_without_writing(db) -> None:
    with Session(db) as session:
        assert ties.validate_assignment(session, areas=["models"], general=None) == '["models"]'
        assert ties.validate_assignment(session, areas=None, general=True) == '["*"]'
        assert ties.validate_assignment(session, areas=None, general=None) is None
        with pytest.raises(ties.FollowingError):
            ties.validate_assignment(session, areas=["nope"], general=None)


def test_update_source_changes_areas_and_kind_together_or_not_at_all(db) -> None:
    feed_id = _feed(db, areas='["health"]', source_kind="news")
    with Session(db) as session:
        ties.update_source(session, feed_id, areas=["models"], kind="voices", kind_given=True)
    row = _row(db, feed_id)
    assert row.areas == '["models"]' and row.source_kind == "voices"
    with Session(db) as session, pytest.raises(ties.FollowingError):
        ties.update_source(session, feed_id, areas=["health"], kind="video", kind_given=True)
    row = _row(db, feed_id)
    assert row.areas == '["models"]' and row.source_kind == "voices"  # the good part was not applied
    with Session(db) as session:
        ties.update_source(session, feed_id, kind=None, kind_given=True)
    assert _row(db, feed_id).source_kind is None and _row(db, feed_id).areas == '["models"]'


def test_update_source_with_nothing_asked_is_refused(db) -> None:
    feed_id = _feed(db)
    with Session(db) as session, pytest.raises(ties.FollowingError, match="at least one"):
        ties.update_source(session, feed_id)
