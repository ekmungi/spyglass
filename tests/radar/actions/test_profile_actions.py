"""The Profile actions, run through the registry against a temporary database."""

import copy

import pytest
from sqlmodel import Session, select

from spyglass_service.radar.actions.registry import ActionContext, run_action
from spyglass_service.radar.models import ActionLog
from spyglass_service.radar.profile import get_profile

from ..profile_support import SAMPLE_PROFILE, store_sample_profile
from ..test_assist_support import make_settings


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


def _stored(ctx: ActionContext) -> dict | None:
    """The stored profile document."""
    with Session(ctx.engine) as session:
        return get_profile(session)


def test_reading_an_empty_spyglass_says_what_is_missing(ctx) -> None:
    result = _run(ctx, "profile_read")
    assert result.ok
    assert result.result["profile"] is None and result.result["complete"] is False
    assert result.result["missing"] == ["a description of you",
                                        "at least one area of interest, on the Following page"]


def test_the_first_statement_on_an_empty_profile_creates_the_profile(ctx) -> None:
    result = _run(ctx, "profile_set_statement", statement="  I follow robotics.  ")
    assert result.ok
    stored = _stored(ctx)
    assert stored["statement"] == "I follow robotics." and stored["sections"] == []
    assert stored["version"] == 1
    assert result.result["complete"] is False
    assert result.result["missing"] == ["at least one area of interest, on the Following page"]


def test_the_first_section_on_an_empty_profile_creates_the_profile_and_makes_a_key(ctx) -> None:
    result = _run(ctx, "profile_add_section", label="Surgical robots", description="Robots in surgery.")
    assert result.ok
    stored = _stored(ctx)
    assert stored["sections"] == [{"key": "surgical-robots", "label": "Surgical robots",
                                   "description": "Robots in surgery."}]
    assert stored["statement"] == ""
    assert result.result["missing"] == ["a description of you"]
    done = _run(ctx, "profile_set_statement", statement="I follow robotics.")
    assert done.result["complete"] is True and done.result["missing"] == []


def test_a_section_key_can_be_given_and_must_be_new(sample) -> None:
    assert _run(sample, "profile_add_section", key="policy", label="Policy").ok
    clash = _run(sample, "profile_add_section", key="policy", label="Policy again")
    assert not clash.ok and "policy" in clash.error
    assert len(_stored(sample)["sections"]) == len(SAMPLE_PROFILE["sections"]) + 1


def test_a_key_made_from_a_label_is_made_unique(sample) -> None:
    # Two different names that make the same key; one name twice is refused (an area's name is unique).
    first = _run(sample, "profile_add_section", label="Labs and research!")
    second = _run(sample, "profile_add_section", label="Labs and research?")
    keys = [s["key"] for s in _stored(sample)["sections"]]
    assert first.ok and second.ok
    assert len(keys) == len(set(keys))


def test_the_limits_of_the_profile_are_plain_errors_and_change_nothing(sample) -> None:
    before = _stored(sample)
    long_statement = _run(sample, "profile_set_statement", statement="x" * 2001)
    assert not long_statement.ok and "2000" in long_statement.error
    for index in range(20 - len(before["sections"])):
        assert _run(sample, "profile_add_section", label=f"Extra {index}").ok
    full = _run(sample, "profile_add_section", label="One too many")
    assert not full.ok and "20" in full.error and "area" in full.error
    assert len(_stored(sample)["sections"]) == 20
    assert _stored(sample)["statement"] == before["statement"]


def test_a_section_is_updated_by_its_key(sample) -> None:
    result = _run(sample, "profile_update_section", key="labs", label="Research labs")
    assert result.ok
    labs = next(s for s in _stored(sample)["sections"] if s["key"] == "labs")
    assert labs["label"] == "Research labs"
    assert labs["description"] == SAMPLE_PROFILE["sections"][1]["description"]
    assert _run(sample, "profile_update_section", key="labs", description="New text").ok
    assert not _run(sample, "profile_update_section", key="nope", label="X").ok
    nothing = _run(sample, "profile_update_section", key="labs")
    assert not nothing.ok and nothing.error


def test_removing_a_section_removes_the_topics_that_use_it(sample) -> None:
    # An area's removal takes its details with it (the reader confirms it through a proposal).
    result = _run(sample, "profile_remove_section", key="models")
    assert result.ok and result.result["details_removed"] == 2
    stored = _stored(sample)
    assert all(t["name"] not in ("New model releases", "Open-weights models") for t in stored["topics"])


def test_a_section_without_topics_can_be_removed_even_the_last_one(ctx) -> None:
    assert _run(ctx, "profile_set_statement", statement="Hello").ok
    assert _run(ctx, "profile_add_section", label="Only").ok
    removed = _run(ctx, "profile_remove_section", key="only")
    assert removed.ok and _stored(ctx)["sections"] == []
    assert removed.result["complete"] is False
    assert not _run(ctx, "profile_remove_section", key="only").ok


def test_the_last_section_goes_with_the_topics_that_point_at_it(ctx) -> None:
    _run(ctx, "profile_add_section", label="Only")
    assert _run(ctx, "profile_add_topic", name="Surgical robots", section="only").ok
    assert _run(ctx, "profile_remove_section", key="only").ok
    assert _stored(ctx)["sections"] == [] and _stored(ctx)["topics"] == []


def test_topics_are_added_moved_and_removed(sample) -> None:
    assert _run(sample, "profile_add_topic", name="Robot hands", section="labs").ok
    assert {"name": "Robot hands", "section": "labs"} in _stored(sample)["topics"]
    assert _run(sample, "profile_move_topic", name="robot hands", section="agents").ok
    assert {"name": "Robot hands", "section": "agents"} in _stored(sample)["topics"]
    assert _run(sample, "profile_move_topic", name="Robot hands", section="").ok
    assert _run(sample, "profile_remove_topic", name="Robot hands").ok
    assert all(t["name"] != "Robot hands" for t in _stored(sample)["topics"])


def test_topic_mistakes_are_plain_errors(sample) -> None:
    before = _stored(sample)
    for result in (
        _run(sample, "profile_add_topic", name="X", section="nope"),
        _run(sample, "profile_add_topic", name="ai regulation", section="health"),
        _run(sample, "profile_move_topic", name="Missing topic", section="labs"),
        _run(sample, "profile_move_topic", name="AI regulation", section="nope"),
        _run(sample, "profile_remove_topic", name="Missing topic"),
    ):
        assert not result.ok and result.error.endswith(".")
    assert _stored(sample) == before


def test_the_topic_limit_is_a_plain_error(ctx) -> None:
    doc = copy.deepcopy(SAMPLE_PROFILE)
    doc["topics"] = [{"name": f"Topic {i}", "section": ""} for i in range(100)]
    store_sample_profile(ctx.engine, doc)
    result = _run(ctx, "profile_add_topic", name="One too many")
    assert not result.ok and "100" in result.error


def test_avoid_phrases_are_added_and_removed(sample) -> None:
    assert _run(sample, "profile_add_avoid", text="Crypto prices").ok
    assert "Crypto prices" in _stored(sample)["avoid"]
    duplicate = _run(sample, "profile_add_avoid", text="crypto prices")
    assert not duplicate.ok
    assert _run(sample, "profile_remove_avoid", text="CRYPTO PRICES").ok
    assert "Crypto prices" not in _stored(sample)["avoid"]
    assert not _run(sample, "profile_remove_avoid", text="Crypto prices").ok


def test_the_avoid_limit_is_a_plain_error(ctx) -> None:
    doc = copy.deepcopy(SAMPLE_PROFILE)
    doc["avoid"] = [f"Phrase {i}" for i in range(50)]
    store_sample_profile(ctx.engine, doc)
    result = _run(ctx, "profile_add_avoid", text="One too many")
    assert not result.ok and "50" in result.error


def test_every_change_raises_the_version_and_adds_one_row_to_the_record(sample) -> None:
    version = _stored(sample)["version"]
    assert _run(sample, "profile_add_avoid", text="Sports betting").ok
    assert _stored(sample)["version"] == version + 1
    with Session(sample.engine) as session:
        rows = session.exec(select(ActionLog)).all()
    assert [(r.actor, r.action, r.outcome) for r in rows] == [("test", "profile_add_avoid", "ok")]


def test_reading_changes_nothing_and_adds_no_row(sample) -> None:
    result = _run(sample, "profile_read")
    assert result.result["complete"] is True and result.result["profile"]["statement"]
    with Session(sample.engine) as session:
        assert session.exec(select(ActionLog)).all() == []


def test_two_writes_at_the_same_moment_both_stay(sample, monkeypatch) -> None:
    import threading
    import time

    from spyglass_service.radar.actions import profile_actions

    real = profile_actions.save_profile

    def slow_save(session, doc):
        """Save after a pause, so two unlocked read-change-save runs would overlap."""
        time.sleep(0.3)
        return real(session, doc)

    monkeypatch.setattr(profile_actions, "save_profile", slow_save)
    outcomes: dict[str, bool] = {}

    def write(action: str, **args) -> None:
        """Run one action and note whether it worked."""
        outcomes[args.get("text") or args.get("name") or args["label"]] = _run(sample, action, **args).ok

    threads = [threading.Thread(target=write, args=("profile_add_avoid",), kwargs={"text": "First thing"}),
               threading.Thread(target=write, args=("profile_add_topic",), kwargs={"name": "Second thing"}),
               threading.Thread(target=write, args=("profile_add_section",), kwargs={"label": "Third thing"})]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    stored = _stored(sample)
    assert all(outcomes.values()), outcomes
    assert "First thing" in stored["avoid"]
    assert any(t["name"] == "Second thing" for t in stored["topics"])
    assert any(s["label"] == "Third thing" for s in stored["sections"])
