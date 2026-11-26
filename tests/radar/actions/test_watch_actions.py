"""The Watch actions: names and subjects, followed, paused, moved and removed through the registry."""

import pytest
from fastapi import HTTPException
from sqlmodel import Session, select

from spyglass_service.radar import tracks
from spyglass_service.radar.actions import watch_actions
from spyglass_service.radar.models import ActionLog, WatchEntity
from spyglass_service.radar.profile import get_profile
from spyglass_service.radar.watch.discover import DiscoverResult

from ..profile_support import store_sample_profile
from .conftest import run


@pytest.fixture
def searches(monkeypatch) -> list[str]:
    """Replace the immediate news search of a followed subject; the list records the queries searched."""
    seen: list[str] = []

    def fake(engine, settings, track):
        seen.append(track["query"])
        return 3

    monkeypatch.setattr(watch_actions, "run_track_now", fake)
    return seen


def _names(ctx) -> list[WatchEntity]:
    """Every stored name of the watch register."""
    with Session(ctx.engine) as session:
        return list(session.exec(select(WatchEntity).order_by(WatchEntity.name)).all())


def test_adding_a_name_follows_it_at_once(source_ctx) -> None:
    result = run(source_ctx, "watch_add_name", name="Falcon Labs", kind="lab", category="AI labs",
                 aliases=["Falcon"])
    assert result.ok and result.result["label"] == "Added the name to the watch list"
    assert result.result["detail"] == "Falcon Labs" and result.result["status"] == "active"
    stored = _names(source_ctx)[0]
    assert stored.kind == "lab" and stored.category == "AI labs" and stored.query == '"Falcon Labs"'


def test_the_same_name_or_an_alias_of_it_is_not_added_twice(source_ctx) -> None:
    run(source_ctx, "watch_add_name", name="Falcon Labs", aliases=["Falcon"])
    again = run(source_ctx, "watch_add_name", name="falcon labs")
    alias = run(source_ctx, "watch_add_name", name="Falcon")
    assert not again.ok and "already" in again.error
    assert not alias.ok
    assert len(_names(source_ctx)) == 1


def test_a_name_of_an_unknown_kind_is_refused(source_ctx) -> None:
    assert not run(source_ctx, "watch_add_name", name="X", kind="planet").ok
    assert _names(source_ctx) == []


def test_pausing_and_resuming_a_name(source_ctx) -> None:
    name_id = run(source_ctx, "watch_add_name", name="Falcon Labs").result["id"]
    paused = run(source_ctx, "watch_set_paused", id=name_id, paused=True)
    assert paused.ok and paused.result["status"] == "muted" and paused.result["label"] == "Paused the name"
    resumed = run(source_ctx, "watch_set_paused", id=name_id, paused=False)
    assert resumed.result["status"] == "active" and resumed.result["label"] == "Resumed the name"


def test_moving_a_name_to_another_group(source_ctx) -> None:
    name_id = run(source_ctx, "watch_add_name", name="Falcon Labs", category="AI labs").result["id"]
    moved = run(source_ctx, "watch_move", id=name_id, to="Regulators")
    assert moved.ok and moved.result["category"] == "Regulators"
    assert moved.result["detail"] == "Falcon Labs to Regulators"
    assert run(source_ctx, "watch_move", id=name_id, to="Other").result["category"] == ""
    assert not run(source_ctx, "watch_move", id=name_id, to="two\nlines").ok


def test_removing_a_name(source_ctx) -> None:
    name_id = run(source_ctx, "watch_add_name", name="Falcon Labs").result["id"]
    result = run(source_ctx, "watch_remove", id=name_id)
    assert result.ok and result.result["detail"] == "Falcon Labs" and _names(source_ctx) == []
    again = run(source_ctx, "watch_remove", id=name_id)
    assert not again.ok and "no name" in again.error


def test_a_name_that_does_not_exist_is_refused_by_every_action(source_ctx) -> None:
    for action, args in (("watch_set_paused", {"paused": True}), ("watch_move", {"to": "X"}), ("watch_remove", {})):
        result = run(source_ctx, action, id=404, **args)
        assert not result.ok and result.error == "There is no name with that number on the watch list."


def test_following_a_subject_stores_it_leaves_the_profile_and_searches_once(source_ctx, searches) -> None:
    store_sample_profile(source_ctx.engine)
    with Session(source_ctx.engine) as session:
        before = get_profile(session)["topics"]
    result = run(source_ctx, "watch_follow_subject", label="Capsule endoscopy AI", section="health")
    assert result.ok and result.result["new_items"] == 3
    assert result.result["label"] == "Followed the subject" and result.result["detail"] == "Capsule endoscopy AI"
    assert searches == ["Capsule endoscopy AI"]  # the query defaults to the label
    with Session(source_ctx.engine) as session:
        assert get_profile(session)["topics"] == before  # an action of the Sources page never writes there
    listed = run(source_ctx, "watch_list").result["subjects"]
    assert [s["label"] for s in listed] == ["Capsule endoscopy AI"] and listed[0]["active"] is True


def test_following_a_subject_in_an_unknown_section_or_twice_fails_plainly_and_searches_nothing(
        source_ctx, searches) -> None:
    store_sample_profile(source_ctx.engine)
    bad = run(source_ctx, "watch_follow_subject", label="Robots", section="nowhere")
    assert not bad.ok and "unknown section" in bad.error
    missing = run(source_ctx, "watch_follow_subject", label="Robots")
    assert not missing.ok
    assert run(source_ctx, "watch_follow_subject", label="Robots", query='"surgical robots"', section="health").ok
    twice = run(source_ctx, "watch_follow_subject", label="robots", section="health")
    assert not twice.ok and "already follow" in twice.error
    assert searches == ['"surgical robots"']
    assert len(tracks.list_tracks(source_ctx.engine)) == 1


def test_following_a_subject_needs_a_profile_with_sections(source_ctx, searches) -> None:
    result = run(source_ctx, "watch_follow_subject", label="Robots", section="health")
    assert not result.ok and "no sections" in result.error and searches == []


def test_pausing_moving_and_unfollowing_a_subject(source_ctx, searches) -> None:
    store_sample_profile(source_ctx.engine)
    subject_id = run(source_ctx, "watch_follow_subject", label="Robots", section="health").result["id"]
    paused = run(source_ctx, "watch_set_paused", target="subject", id=subject_id, paused=True)
    assert paused.ok and paused.result["active"] is False and paused.result["label"] == "Paused the subject"
    assert tracks.active_queries(source_ctx.engine) == []
    moved = run(source_ctx, "watch_move", target="subject", id=subject_id, to="industry")
    assert moved.ok and moved.result["section"] == "industry"
    assert not run(source_ctx, "watch_move", target="subject", id=subject_id, to="nowhere").ok
    gone = run(source_ctx, "watch_unfollow_subject", id=subject_id)
    assert gone.ok and gone.result["detail"] == "Robots" and tracks.list_tracks(source_ctx.engine) == []
    with Session(source_ctx.engine) as session:
        assert "Robots" not in [t["name"] for t in get_profile(session)["topics"]]
    assert run(source_ctx, "watch_unfollow_subject", id=subject_id).error == "There is no subject with that number."


def test_the_list_shows_names_suggestions_and_subjects(source_ctx, searches) -> None:
    store_sample_profile(source_ctx.engine)
    run(source_ctx, "watch_add_name", name="Falcon Labs")
    run(source_ctx, "watch_follow_subject", label="Robots", section="health")
    with Session(source_ctx.engine) as session:
        session.add(WatchEntity(name="Suggested Org", kind="company", status="suggested", section="labs"))
        session.add(WatchEntity(name="Hidden Org", kind="company", status="rejected"))
        session.commit()
    got = run(source_ctx, "watch_list").result
    assert [n["name"] for n in got["names"]] == ["Falcon Labs"]
    assert [n["name"] for n in got["suggested"]] == ["Suggested Org"]
    assert [s["label"] for s in got["subjects"]] == ["Robots"]


def test_proposing_names_keeps_the_verified_ones_as_suggestions(source_ctx, monkeypatch) -> None:
    monkeypatch.setattr(watch_actions, "require_judging_engine", lambda settings: None)
    seen = {}

    def fake(engine, settings, topic):
        seen["topic"] = topic
        with Session(engine) as session:
            from spyglass_service.radar.watch.registry import create_entity, entity_dict
            stored = create_entity(session, "Falcon Labs", kind="lab", category="AI labs", status="suggested",
                                   added_via="discovered", why="Builds open models.", topic=topic)
            return DiscoverResult(accepted=[entity_dict(stored)], rejected=["Nonexistent Inc"], existing=["Known"])

    monkeypatch.setattr(watch_actions, "discover_detailed", fake)
    result = run(source_ctx, "watch_propose_names", topic="open models")
    assert result.ok and seen["topic"] == "open models"
    assert [n["name"] for n in result.result["suggested"]] == ["Falcon Labs"]
    assert result.result["not_confirmed"] == 1 and result.result["already_known"] == 1
    assert _names(source_ctx)[0].status == "suggested"


def test_proposing_names_without_an_engine_says_so_and_changes_nothing(source_ctx, monkeypatch) -> None:
    def no_engine(settings):
        raise HTTPException(status_code=409, detail="No AI engine is ready to judge.")

    monkeypatch.setattr(watch_actions, "require_judging_engine", no_engine)
    monkeypatch.setattr(watch_actions, "discover_detailed", lambda *a: pytest.fail("must not run"))
    result = run(source_ctx, "watch_propose_names", topic="open models")
    assert not result.ok and result.error == "No AI engine is ready to judge."


def test_writes_are_recorded_and_the_list_is_not(source_ctx) -> None:
    run(source_ctx, "watch_list")
    run(source_ctx, "watch_add_name", name="Falcon Labs")
    with Session(source_ctx.engine) as session:
        assert [r.action for r in session.exec(select(ActionLog)).all()] == ["watch_add_name"]


@pytest.mark.parametrize("website", ["javascript:alert(1)", "ftp://example.org", "example.org", "not a link",
                                     "https://", "file:///C:/x"])
def test_the_website_of_a_name_is_empty_or_a_web_address(source_ctx, website) -> None:
    result = run(source_ctx, "watch_add_name", name="Falcon Labs", website=website)
    assert not result.ok and "website" in result.error
    assert _names(source_ctx) == []


def test_a_web_address_or_nothing_is_accepted_as_the_website(source_ctx) -> None:
    assert run(source_ctx, "watch_add_name", name="A", website="https://falcon.example.org/about").ok
    assert run(source_ctx, "watch_add_name", name="B", website="").ok
    assert run(source_ctx, "watch_add_name", name="C").ok
    stored = {n.name: n.website for n in _names(source_ctx)}
    assert stored == {"A": "https://falcon.example.org/about", "B": None, "C": None}
