# ruff: noqa: F811
"""Tests for the small functions that change areas and their details through the profile."""

import pytest
from sqlmodel import Session, select

from spyglass_service.models import Feed
from spyglass_service.radar import areas
from spyglass_service.radar.areas import AreaNotFound, FollowingError
from spyglass_service.radar.profile import get_profile

from .profile_support import SAMPLE_PROFILE
from .test_assist_support import db, empty_db  # noqa: F401


def _profile(engine) -> dict:
    """The stored profile."""
    with Session(engine) as session:
        return get_profile(session)


def _keys(engine) -> list[str]:
    """The keys of the stored areas, in order."""
    return [s["key"] for s in _profile(engine)["sections"]]


def _details(engine, key: str) -> list[str]:
    """The names of the stored details of one area."""
    return [t["name"] for t in _profile(engine)["topics"] if t["section"] == key]


def _feed(engine, url: str, areas_text: str | None) -> None:
    """Store a feed tied to the given stored areas text."""
    with Session(engine) as session:
        session.add(Feed(feed_url=url, name=url, kind="rss", added_via="manual", areas=areas_text))
        session.commit()


# ---- add -------------------------------------------------------------------------------------


def test_add_area_makes_a_key_from_the_name_and_bumps_the_version(db) -> None:
    before = _profile(db)["version"]
    with Session(db) as session:
        section = areas.add_area(session, "Quantum computing!", "What is new in qubits.")
    assert section == {"key": "quantum-computing", "label": "Quantum computing!",
                       "description": "What is new in qubits."}
    assert _keys(db)[-1] == "quantum-computing"
    assert _profile(db)["version"] == before + 1


def test_add_area_starts_a_profile_when_none_is_stored(empty_db) -> None:
    with Session(empty_db) as session:
        areas.add_area(session, "Health")
    assert _profile(empty_db)["sections"] == [{"key": "health", "label": "Health", "description": ""}]
    assert _profile(empty_db)["statement"] == ""


def test_add_area_keeps_a_key_unique_and_takes_a_given_one(db) -> None:
    with Session(db) as session:
        areas.add_area(session, "Models", key="models-two")
        second = areas.add_area(session, "Agents and more")
    assert "models-two" in _keys(db)
    assert second["key"] == "agents-and-more"
    with Session(db) as session, pytest.raises(FollowingError, match="already exists"):
        areas.add_area(session, "Another", key="models")


def test_add_area_refuses_a_name_already_in_use_and_a_twenty_first_area(db) -> None:
    with Session(db) as session, pytest.raises(FollowingError, match="already an area called"):
        areas.add_area(session, "  models & PLATFORMS ")
    with Session(db) as session:
        for n in range(14):
            areas.add_area(session, f"Field number {n}")
    assert len(_keys(db)) == 20
    with Session(db) as session, pytest.raises(FollowingError, match="at most 20"):
        areas.add_area(session, "One too many")
    assert len(_keys(db)) == 20


def test_add_area_refuses_an_empty_name(db) -> None:
    with Session(db) as session, pytest.raises(FollowingError):
        areas.add_area(session, "   ")


# ---- rename, describe, reorder ---------------------------------------------------------------


def test_update_area_changes_the_name_and_the_description_separately(db) -> None:
    with Session(db) as session:
        areas.update_area(session, "health", label="Medical AI")
        areas.update_area(session, "health", description="Only regulation and trials.")
    section = next(s for s in _profile(db)["sections"] if s["key"] == "health")
    assert section == {"key": "health", "label": "Medical AI", "description": "Only regulation and trials."}
    assert _details(db, "health") == ["AI in medical imaging", "AI regulation"]  # details stay


def test_update_area_refuses_unknown_keys_nothing_to_change_and_a_taken_name(db) -> None:
    with Session(db) as session, pytest.raises(AreaNotFound, match="no area with the key nope"):
        areas.update_area(session, "nope", label="X")
    with Session(db) as session, pytest.raises(FollowingError, match="nothing to change"):
        areas.update_area(session, "health")
    with Session(db) as session, pytest.raises(FollowingError, match="already an area called"):
        areas.update_area(session, "health", label="Labs & research")
    # keeping its own name is not a clash
    with Session(db) as session:
        areas.update_area(session, "health", label="Healthcare AI & medtech", description="x")


def test_update_area_can_rename_and_move_in_one_change(db) -> None:
    before = _profile(db)["version"]
    with Session(db) as session:
        areas.update_area(session, "direction", label="The road ahead", position=0)
    assert _keys(db)[0] == "direction" and _profile(db)["sections"][0]["label"] == "The road ahead"
    assert _profile(db)["version"] == before + 1


def test_move_area_puts_it_at_a_position_and_clamps(db) -> None:
    with Session(db) as session:
        assert areas.move_area(session, "health", 0)[0] == "health"
    assert _keys(db)[0] == "health"
    with Session(db) as session:
        order = areas.move_area(session, "health", 99)
    assert order[-1] == "health" and _keys(db) == order
    assert sorted(order) == sorted(s["key"] for s in SAMPLE_PROFILE["sections"])
    with Session(db) as session, pytest.raises(AreaNotFound):
        areas.move_area(session, "nope", 1)


# ---- details ---------------------------------------------------------------------------------


def test_add_and_remove_a_detail(db) -> None:
    with Session(db) as session:
        assert areas.add_detail(session, "health", " Surgical robots ")[-1] == "Surgical robots"
    assert _details(db, "health")[-1] == "Surgical robots"
    with Session(db) as session:
        assert "Surgical robots" not in areas.remove_detail(session, "health", "surgical ROBOTS")
    assert _details(db, "health") == ["AI in medical imaging", "AI regulation"]


def test_a_detail_is_refused_twice_in_one_area_unknown_area_or_missing_detail(db) -> None:
    with Session(db) as session, pytest.raises(FollowingError, match="already a detail"):
        areas.add_detail(session, "health", "ai regulation")
    with Session(db) as session, pytest.raises(AreaNotFound):
        areas.add_detail(session, "nope", "X")
    with Session(db) as session, pytest.raises(FollowingError, match="no detail called"):
        areas.remove_detail(session, "health", "Not there")
    with Session(db) as session, pytest.raises(FollowingError):
        areas.add_detail(session, "health", "x" * 201)


def test_set_details_replaces_the_whole_list_of_one_area_only(db) -> None:
    other = _details(db, "models")
    with Session(db) as session:
        result = areas.set_details(session, "health", ["B first", "a second", "b FIRST", "Third"])
    assert result == ["B first", "a second", "Third"]  # a repeat is dropped, the order kept
    assert _details(db, "health") == result
    assert _details(db, "models") == other


def test_set_details_can_empty_an_area_and_keeps_the_hundred_topic_limit(db) -> None:
    with Session(db) as session:
        assert areas.set_details(session, "health", []) == []
    assert _details(db, "health") == []
    with Session(db) as session, pytest.raises(FollowingError, match="at most 100"):
        areas.set_details(session, "health", [f"Detail {n}" for n in range(120)])
    assert _details(db, "health") == []


# ---- remove ----------------------------------------------------------------------------------


def test_remove_area_takes_its_details_and_its_key_from_every_source_and_reports_both(db) -> None:
    _feed(db, "https://example.test/1", '["health"]')
    _feed(db, "https://example.test/2", '["health","models"]')
    _feed(db, "https://example.test/3", '["*"]')
    _feed(db, "https://example.test/4", None)
    with Session(db) as session:
        assert areas.area_impact(session, "health") == {"details": 2, "sources": 2}
        result = areas.remove_area(session, "health")
    assert result == {"details_removed": 2, "sources_affected": 2}
    assert "health" not in _keys(db)
    assert _details(db, "health") == [] and all(t["section"] != "health" for t in _profile(db)["topics"])
    with Session(db) as session:
        stored = {f.feed_url[-1]: f.areas for f in session.exec(select(Feed)).all()}
    assert stored =={"1": "[]", "2": '["models"]', "3": '["*"]', "4": None}


def test_remove_area_with_nothing_attached_reports_zeros_and_an_unknown_key_changes_nothing(db) -> None:
    with Session(db) as session:
        assert areas.remove_area(session, "direction") == {"details_removed": 0, "sources_affected": 0}
    before = _profile(db)
    with Session(db) as session, pytest.raises(AreaNotFound):
        areas.remove_area(session, "nope")
    assert _profile(db) == before


def test_removing_every_area_leaves_a_profile_with_no_area(db) -> None:
    with Session(db) as session:
        for key in _keys(db):
            areas.remove_area(session, key)
    assert _profile(db)["sections"] == [] and _profile(db)["topics"] == []
    assert _profile(db)["statement"] == SAMPLE_PROFILE["statement"]


def test_a_refused_removal_changes_neither_the_profile_nor_the_sources(db, monkeypatch) -> None:
    _feed(db, "https://example.test/1", '["health"]')
    before = _profile(db)

    def refuse(_session, _doc):
        """Pretend the profile cannot be saved."""
        raise areas.ProfileError("too many")

    monkeypatch.setattr(areas, "save_profile", refuse)
    with Session(db) as session, pytest.raises(FollowingError):
        areas.remove_area(session, "health")
    assert _profile(db) == before
    with Session(db) as session:
        assert session.exec(select(Feed)).one().areas == '["health"]'


def test_the_profile_actions_and_these_functions_share_one_lock() -> None:
    from spyglass_service.radar.actions import profile_actions
    from spyglass_service.radar.profile import PROFILE_WRITE_LOCK

    assert profile_actions._WRITE_LOCK is PROFILE_WRITE_LOCK
    with PROFILE_WRITE_LOCK:  # re-entrant: an action that holds it may call these functions
        with PROFILE_WRITE_LOCK:
            pass
