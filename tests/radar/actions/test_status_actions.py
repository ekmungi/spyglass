"""The status action: the set-up state, the last collection and each failing source with its reason."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session, select

from spyglass_service.models import Feed, RunLog
from spyglass_service.radar.actions.registry import ActionContext, run_action
from spyglass_service.radar.collector_labels import COLLECTOR_LABELS

from ..test_assist_support import make_settings

REAL_SETUP_STATE = True


@pytest.fixture
def ctx(engine, tmp_path) -> ActionContext:
    """A context over an empty database."""
    return ActionContext(engine, make_settings(tmp_path), None)


def _status(ctx: ActionContext) -> dict:
    """Run status_read and return its result."""
    result = run_action(ctx, "status_read", {}, actor="test")
    assert result.ok, result.error
    return result.result


def test_an_empty_spyglass_reports_what_is_missing_and_no_collection(ctx) -> None:
    status = _status(ctx)
    assert status["setup"]["ready"] is False
    assert status["setup"]["missing"] == ["engine", "introduction", "areas", "sources"]
    assert status["last_collection"] is None and status["failing"] == []


def test_the_last_collection_and_each_failing_source_are_reported_with_their_reason(ctx) -> None:
    now = datetime.now(UTC)
    with Session(ctx.engine) as session:
        session.add(RunLog(source="radar:news", status="ok", detail="5 new items",
                           started_at=now - timedelta(hours=2), finished_at=now - timedelta(hours=2)))
        session.add(RunLog(source="radar:hn", status="error", detail="Hacker News did not answer.",
                           started_at=now - timedelta(hours=1), finished_at=now - timedelta(hours=1)))
        session.add(Feed(feed_url="https://a.example.test/feed", name="Broken feed", kind="rss",
                         added_via="manual", last_fetch_status="error", last_error="404 Not Found"))
        session.add(Feed(feed_url="https://b.example.test/feed", name="Good feed", kind="rss",
                         added_via="manual", last_fetch_status="ok"))
        session.add(Feed(feed_url="https://c.example.test/feed", name="Hidden broken feed", kind="rss",
                         added_via="manual", enabled=False, last_fetch_status="error", last_error="x"))
        session.commit()
    status = _status(ctx)
    last = status["last_collection"]
    assert last["at"] is not None
    assert {c["key"]: c["status"] for c in last["collectors"]}["news"] == "ok"
    failing = {row["name"]: row for row in status["failing"]}
    hn = COLLECTOR_LABELS.get("hn", "hn")
    assert set(failing) == {hn, "Broken feed"}
    assert failing["Broken feed"]["reason"] == "404 Not Found"
    assert failing[hn]["reason"] == "Hacker News did not answer."


def test_reading_the_status_adds_no_row_to_the_record_of_writes(ctx) -> None:
    from spyglass_service.radar.models import ActionLog

    _status(ctx)
    with Session(ctx.engine) as session:
        assert session.exec(select(ActionLog)).all() == []


def test_the_labels_live_in_a_module_that_imports_nothing_of_the_service() -> None:
    import ast
    import inspect

    from spyglass_service.radar import collector_labels

    tree = ast.parse(inspect.getsource(collector_labels))
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
    from spyglass_service.radar.actions import status_actions

    assert "radar.api" not in inspect.getsource(status_actions)
