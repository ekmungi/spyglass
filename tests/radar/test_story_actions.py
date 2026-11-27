"""The story read of the Following page: the kept headlines of one area, best first, as outside text."""

from datetime import UTC, datetime, timedelta

from sqlmodel import Session

from spyglass_service.models import Item
from spyglass_service.radar.actions.registry import ActionContext, run_action
from spyglass_service.radar.actions.story_actions import MAX_STORIES
from spyglass_service.radar.agents.definitions import AGENTS, returns_outside
from spyglass_service.radar.models import Assessment

from .test_assist_support import clean_assist_env, empty_db as db, make_settings  # noqa: F401


def _story(session: Session, number: int, *, section: str, tier: str = "notable", score: int = 60,
           headline: str | None = None, days_ago: int = 1) -> None:
    """Store one collected item with its judgement."""
    fetched = (datetime.now(UTC) - timedelta(days=days_ago)).replace(tzinfo=None)
    item = Item(source="rss", external_id=f"id-{number}", title=f"Raw title {number}",
                url=f"https://site.example/{number}", fetched_at=fetched)
    session.add(item)
    session.flush()
    session.add(Assessment(item_id=item.id, section=section, tier=tier, score=score, headline=headline))


def _ctx(db, tmp_path) -> ActionContext:  # noqa: F811 -- `db` is the fixture
    """A context with one area, Battery rules (key "rules")."""
    ctx = ActionContext(db, make_settings(tmp_path), None)
    assert run_action(ctx, "profile_add_section", {"label": "Battery rules", "key": "rules"}, actor="test").ok
    return ctx


def test_it_answers_with_the_kept_headlines_of_the_area_best_first(tmp_path, db) -> None:  # noqa: F811
    ctx = _ctx(db, tmp_path)
    with Session(db) as session:
        _story(session, 1, section="rules", score=62, headline="EU sets recycling quotas")
        _story(session, 2, section="rules", score=91, headline="Battery passport becomes law")
        _story(session, 3, section="rules", score=70)  # no rewritten headline: the title stands in
        _story(session, 4, section="rules", tier="out", score=10, headline="Judged out")
        _story(session, 5, section="other", headline="Another area")
        _story(session, 6, section="rules", headline="Too old", days_ago=45)
        session.commit()
    result = run_action(ctx, "sources_area_stories", {"key": "rules"}, actor="test")
    assert result.ok
    assert result.result == {"area": "rules", "days": 30, "stories": [
        "Battery passport becomes law", "Raw title 3", "EU sets recycling quotas"]}


def test_it_answers_with_at_most_forty_headlines(tmp_path, db) -> None:  # noqa: F811
    ctx = _ctx(db, tmp_path)
    with Session(db) as session:
        for number in range(MAX_STORIES + 5):
            _story(session, number, section="rules", headline=f"Story {number}")
        session.commit()
    result = run_action(ctx, "sources_area_stories", {"key": "rules"}, actor="test")
    assert len(result.result["stories"]) == MAX_STORIES


def test_an_unknown_area_is_refused_in_a_plain_sentence(tmp_path, db) -> None:  # noqa: F811
    ctx = _ctx(db, tmp_path)
    result = run_action(ctx, "sources_area_stories", {"key": "nothing"}, actor="test")
    assert not result.ok and result.error == "There is no area with the key nothing."


def test_only_the_following_assistant_may_run_it_and_it_counts_as_outside_text() -> None:
    assert "sources_area_stories" in AGENTS["sources"].actions
    assert "sources_area_stories" not in AGENTS["profile"].actions
    assert "sources_area_stories" not in AGENTS["settings"].actions
    assert returns_outside("sources_area_stories")
