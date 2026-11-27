"""The area actions of the Following page: one shared way to change an area or a detail, and the page they belong to."""

import json

import pytest
from sqlmodel import Session

from spyglass_service.models import Feed
from spyglass_service.radar.actions.registry import ActionContext, get_action, run_action
from spyglass_service.radar.profile import get_profile

from ..profile_support import store_sample_profile
from ..test_assist_support import make_settings

AREA_ACTIONS = ("profile_add_section", "profile_update_section", "profile_move_section",
                "profile_remove_section", "profile_add_detail", "profile_remove_detail")


@pytest.fixture
def ctx(engine, tmp_path) -> ActionContext:
    """A context over a database with no profile stored."""
    return ActionContext(engine, make_settings(tmp_path), None)


@pytest.fixture
def sample(ctx) -> ActionContext:
    """The same context after the sample profile is stored."""
    store_sample_profile(ctx.engine)
    return ctx


def _run(ctx: ActionContext, action: str, /, **args):
    """Run one action as the test actor."""
    return run_action(ctx, action, args, actor="test")


def _stored(ctx: ActionContext) -> dict:
    """The stored profile document."""
    with Session(ctx.engine) as session:
        return get_profile(session)


def _feed(ctx: ActionContext, areas: list[str]) -> int:
    """Store a feed tied to `areas`; return its id."""
    with Session(ctx.engine) as session:
        feed = Feed(feed_url="https://news.example/rss", name="Example News", kind="rss",
                    added_via="manual", areas=json.dumps(areas))
        session.add(feed)
        session.commit()
        session.refresh(feed)
        return feed.id


def test_the_area_actions_belong_to_the_following_page_and_the_topic_actions_to_no_page() -> None:
    for name in AREA_ACTIONS:
        assert get_action(name).page == "sources", name
    for name in ("profile_add_topic", "profile_move_topic", "profile_remove_topic"):
        assert get_action(name).page == "topics", name
    for name in ("profile_read", "profile_set_statement", "profile_add_avoid", "profile_remove_avoid"):
        assert get_action(name).page == "profile", name


def test_adding_an_area_answers_the_area_and_never_the_text_about_the_reader(sample) -> None:
    result = _run(sample, "profile_add_section", label="Battery rules", description="Laws on batteries.")
    assert result.ok, result.error
    assert result.result["area"] == {"key": "battery-rules", "label": "Battery rules",
                                     "description": "Laws on batteries.", "details": []}
    assert "profile" not in result.result
    assert _stored(sample)["statement"] not in json.dumps(result.result)
    assert result.result["label"] == "Added the area" and result.result["detail"] == "Battery rules"


def test_an_area_name_already_in_use_is_refused_by_the_shared_function(sample) -> None:
    before = _stored(sample)
    clash = _run(sample, "profile_add_section", label="labs & RESEARCH")
    assert not clash.ok and "already an area" in clash.error
    assert _stored(sample) == before


def test_an_area_is_renamed_and_described_by_its_key(sample) -> None:
    result = _run(sample, "profile_update_section", key="labs", label="Research labs",
                  description="Papers from labs.")
    assert result.ok and result.result["area"]["label"] == "Research labs"
    labs = next(s for s in _stored(sample)["sections"] if s["key"] == "labs")
    assert labs == {"key": "labs", "label": "Research labs", "description": "Papers from labs."}


def test_an_area_is_moved_to_a_place(sample) -> None:
    result = _run(sample, "profile_move_section", key="direction", position=0)
    assert result.ok and result.result["keys"][0] == "direction"
    assert _stored(sample)["sections"][0]["key"] == "direction"
    assert not _run(sample, "profile_move_section", key="nope", position=0).ok
    assert not _run(sample, "profile_move_section", key="labs", position=-1).ok


def test_removing_an_area_removes_its_details_and_its_tie_on_every_source(sample) -> None:
    feed_id = _feed(sample, ["models", "labs"])
    result = _run(sample, "profile_remove_section", key="models")
    assert result.ok, result.error
    assert result.result["details_removed"] == 2 and result.result["sources_affected"] == 1
    stored = _stored(sample)
    assert all(s["key"] != "models" for s in stored["sections"])
    assert all(t["section"] != "models" for t in stored["topics"])
    with Session(sample.engine) as session:
        assert json.loads(session.get(Feed, feed_id).areas) == ["labs"]


def test_removing_an_area_that_does_not_exist_changes_nothing(sample) -> None:
    before = _stored(sample)
    result = _run(sample, "profile_remove_section", key="nope")
    assert not result.ok and "nope" in result.error
    assert _stored(sample) == before


def test_details_are_added_to_and_removed_from_one_area(sample) -> None:
    added = _run(sample, "profile_add_detail", key="labs", name="Robot hands")
    assert added.ok and added.result["area"]["details"][-1] == "Robot hands"
    again = _run(sample, "profile_add_detail", key="labs", name="robot HANDS")
    assert not again.ok and again.error.endswith(".")
    other_area = _run(sample, "profile_add_detail", key="agents", name="Robot hands")
    assert other_area.ok, "the same detail may sit in two areas"
    removed = _run(sample, "profile_remove_detail", key="labs", name="robot hands")
    assert removed.ok and "Robot hands" not in removed.result["area"]["details"]
    assert {"name": "Robot hands", "section": "agents"} in _stored(sample)["topics"]
    missing = _run(sample, "profile_remove_detail", key="labs", name="Robot hands")
    assert not missing.ok and missing.error.endswith(".")


def test_a_detail_needs_an_area_that_exists(sample) -> None:
    before = _stored(sample)
    result = _run(sample, "profile_add_detail", key="nope", name="Robot hands")
    assert not result.ok and "nope" in result.error
    assert _stored(sample) == before


def test_an_area_write_says_what_the_profile_still_misses_in_the_words_of_the_pages(ctx) -> None:
    result = _run(ctx, "profile_add_section", label="Surgical robots")
    assert result.ok and result.result["missing"] == ["a description of you"]
    assert result.result["complete"] is False
    removed = _run(ctx, "profile_remove_section", key="surgical-robots")
    assert removed.ok
    assert removed.result["missing"] == ["a description of you",
                                         "at least one area of interest, on the Following page"]
