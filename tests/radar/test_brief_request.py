"""A brief the reader asks for: made after a collection, also when one is already running."""

import threading
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from spyglass_service.radar import scheduler as scheduler_module
from spyglass_service.radar import scheduler_request
from spyglass_service.radar.api import briefs as briefs_api
from spyglass_service.radar.models import RadarBrief, dumps

from .test_scheduler_catchup import Clock, _scheduler, _wait_for
from .test_sources_support import make_engine, make_settings

NOON = datetime(2026, 11, 12, 12, 0, tzinfo=UTC)
TODAY = NOON.date()


@pytest.fixture
def engine(tmp_path):
    """An empty database."""
    engine = make_engine(tmp_path)
    yield engine
    engine.dispose()


def _add_brief(engine, day: str) -> None:
    """Store a brief without stories for `day`."""
    with Session(engine) as session:
        session.add(RadarBrief(day=day, doc=dumps({"day": day, "generated_at": f"{day}T06:30:00+00:00",
                                                   "sections": []})))
        session.commit()


def _paused(calls: list[str]):
    """A first stage that waits for `release`, and the event that says it was reached."""
    started, release = threading.Event(), threading.Event()

    def legacy():
        calls.append("legacy")
        started.set()
        release.wait(5)

    return legacy, started, release


def _composer(engine, calls: list[str], holder: dict):
    """A compose stage that stores the brief of the day the cycle was given."""
    def compose():
        day = holder["s"].brief_day or holder["s"]._now().date().isoformat()
        calls.append(f"compose {day}")
        _add_brief(engine, day)
        return "composed"
    return compose


def _with_composer(engine, calls: list[str], clock=None, **stages):
    """A scheduler at noon whose compose stage really stores a brief."""
    holder: dict = {}
    holder["s"] = _scheduler(engine, calls, clock or Clock(NOON),
                             compose=_composer(engine, calls, holder), **stages)
    return holder["s"]


def _composed(calls: list[str]) -> list[str]:
    """The compose calls among the stage calls."""
    return [call for call in calls if call.startswith("compose")]


def test_a_request_collects_judges_and_writes_the_brief(engine) -> None:
    calls: list[str] = []
    scheduler = _with_composer(engine, calls)
    assert scheduler.request_brief() is True
    assert _wait_for(lambda: not scheduler.running)
    assert calls == ["legacy", "radar", "raindrop", "embed", "pipeline", "watch", "compose 2026-11-12"]
    assert scheduler.status()["last_brief"]["result"] == "ok"
    assert scheduler.brief_coming() is False


def test_a_request_during_a_collection_is_served_when_it_ends(engine) -> None:
    """The running collection is not repeated: the brief is written at its end."""
    calls: list[str] = []
    legacy, started, release = _paused(calls)
    scheduler = _with_composer(engine, calls, legacy=legacy)
    assert scheduler.start_cycle_in_background("schedule")
    assert started.wait(5)
    assert scheduler.brief_coming() is False
    assert scheduler.request_brief() is False
    assert scheduler.brief_coming() is True
    release.set()
    assert _wait_for(lambda: not scheduler.running)
    assert calls.count("legacy") == 1
    assert calls[-1] == "compose 2026-11-12"
    assert scheduler.brief_coming() is False


def test_a_request_before_midnight_keeps_its_day(engine) -> None:
    calls: list[str] = []
    clock = Clock(datetime(2026, 11, 12, 23, 50, tzinfo=UTC))
    legacy, started, release = _paused(calls)
    scheduler = _with_composer(engine, calls, clock, legacy=legacy)
    assert scheduler.request_brief() is True
    assert started.wait(5)
    clock.now = datetime(2026, 11, 13, 0, 20, tzinfo=UTC)
    release.set()
    assert _wait_for(lambda: not scheduler.running)
    assert _composed(calls) == ["compose 2026-11-12"]
    assert scheduler.status()["last_brief"]["day"] == "2026-11-12"


def test_a_brief_written_meanwhile_is_left_alone(engine) -> None:
    """A reader who composed one while waiting does not get another list under their eyes."""
    calls: list[str] = []
    legacy, started, release = _paused(calls)
    scheduler = _with_composer(engine, calls, legacy=legacy)
    scheduler.request_brief()
    assert started.wait(5)
    _add_brief(engine, "2026-11-12")
    release.set()
    assert _wait_for(lambda: not scheduler.running)
    assert _composed(calls) == []
    assert scheduler.brief_coming() is False


def test_a_request_while_the_brief_is_already_being_made_writes_it_once(engine) -> None:
    calls: list[str] = []
    legacy, started, release = _paused(calls)
    scheduler = _with_composer(engine, calls, legacy=legacy)
    assert scheduler.start_cycle_in_background("catch-up", compose=True)
    assert started.wait(5)
    assert scheduler.brief_coming() is True
    assert scheduler.request_brief() is False
    release.set()
    assert _wait_for(lambda: not scheduler.running)
    assert _composed(calls) == ["compose 2026-11-12"]
    assert calls.count("legacy") == 1


def test_a_request_during_a_backup_starts_a_collection_right_after_it(engine) -> None:
    """A backup or an assessment holds the same lock but ends without looking for new stories."""
    calls: list[str] = []
    scheduler = _with_composer(engine, calls)
    assert scheduler._acquire(0)
    assert scheduler.request_brief() is False
    assert calls == []
    scheduler._release()
    assert _wait_for(lambda: "compose 2026-11-12" in calls)
    assert _wait_for(lambda: not scheduler.running)
    assert calls.count("legacy") == 1


def test_requests_on_both_sides_of_midnight_are_both_served(engine) -> None:
    """The brief asked for before midnight still counts as coming, and a second request keeps it."""
    calls: list[str] = []
    clock = Clock(datetime(2026, 11, 12, 23, 50, tzinfo=UTC))
    legacy, started, release = _paused(calls)
    scheduler = _with_composer(engine, calls, clock, legacy=legacy)
    scheduler.request_brief()
    assert started.wait(5)
    clock.now = datetime(2026, 11, 13, 0, 5, tzinfo=UTC)
    assert scheduler.brief_coming() is True
    scheduler.request_brief()
    release.set()
    assert _wait_for(lambda: not scheduler.running)
    assert _composed(calls) == ["compose 2026-11-12", "compose 2026-11-13"]
    assert scheduler.brief_coming() is False


def _daily_job_waits(scheduler) -> threading.Thread:
    """The daily job, started while another cycle holds the lock."""
    daily = threading.Thread(target=scheduler._daily_brief)
    daily.start()
    daily.join(0.2)
    assert daily.is_alive()
    return daily


@pytest.mark.parametrize("asked_first", [True, False])
def test_the_daily_job_does_not_repeat_the_brief_it_waited_for(engine, asked_first) -> None:
    """Otherwise it collects again and replaces the brief the reader has just opened."""
    calls: list[str] = []
    legacy, started, release = _paused(calls)
    scheduler = _with_composer(engine, calls, legacy=legacy)
    assert scheduler.start_cycle_in_background("schedule")
    assert started.wait(5)
    if asked_first:
        scheduler.request_brief()
    daily = _daily_job_waits(scheduler)
    if not asked_first:
        scheduler.request_brief()
    release.set()
    daily.join(5)
    assert not scheduler.running
    assert _composed(calls) == ["compose 2026-11-12"]
    assert calls.count("legacy") == 1


def test_the_daily_job_still_replaces_a_brief_composed_at_once(engine) -> None:
    """Compose now writes from what is judged so far; the daily brief comes after a full collection."""
    calls: list[str] = []
    legacy, started, release = _paused(calls)
    scheduler = _scheduler(engine, calls, Clock(NOON), legacy=legacy)
    scheduler.request_brief()
    assert started.wait(5)
    _add_brief(engine, "2026-11-12")
    daily = _daily_job_waits(scheduler)
    release.set()
    daily.join(5)
    assert calls.count("legacy") == 2
    assert calls.count("compose") == 1


def test_a_request_outlives_a_daily_job_that_gives_up(engine, monkeypatch) -> None:
    monkeypatch.setattr(scheduler_module, "BRIEF_WAIT_SECONDS", 0.05)
    calls: list[str] = []
    legacy, started, release = _paused(calls)
    scheduler = _with_composer(engine, calls, legacy=legacy)
    scheduler.start_cycle_in_background("schedule")
    assert started.wait(5)
    scheduler.request_brief()
    scheduler._daily_brief()
    assert scheduler.status()["last_brief"]["result"] == "skipped"
    assert scheduler.brief_coming() is True
    release.set()
    assert _wait_for(lambda: not scheduler.running)
    assert _composed(calls) == ["compose 2026-11-12"]


def test_a_request_while_a_sent_in_link_is_judged_does_not_collect_again(engine) -> None:
    """A link sent in during a cycle is judged at its end; a request in that moment joins the cycle."""
    calls: list[str] = []
    holder: dict = {}

    def pipeline():
        calls.append("pipeline")
        if calls.count("pipeline") == 1:
            holder["s"].kick_assessment()
        else:
            holder["s"].request_brief()
        return {"n": 1}

    holder["s"] = scheduler = _with_composer(engine, calls, pipeline=pipeline)
    scheduler.run_cycle()
    assert _wait_for(lambda: not scheduler.running)
    assert calls.count("legacy") == 1
    assert _composed(calls) == ["compose 2026-11-12"]


def test_the_catch_up_check_serves_a_request_that_nothing_picked_up(engine) -> None:
    """Another Spyglass process held the lock file, so no release in this one served the request."""
    calls: list[str] = []
    scheduler = _with_composer(engine, calls, Clock(datetime(2026, 11, 12, 5, 0, tzinfo=UTC)))
    scheduler._cycle_lock.acquire()
    assert scheduler.request_brief() is False
    scheduler._cycle_lock.release()
    assert scheduler.catchup() is False
    assert _wait_for(lambda: not scheduler.running and not scheduler.brief_coming())
    assert _composed(calls) == ["compose 2026-11-12"]


def test_a_database_that_does_not_answer_does_not_lose_the_request(engine, monkeypatch) -> None:
    def locked(engine, day):
        raise OperationalError("select", {}, Exception("database is locked"))

    calls: list[str] = []
    scheduler = _with_composer(engine, calls)
    monkeypatch.setattr(scheduler_request, "brief_exists", locked)
    scheduler.request_brief()
    assert _wait_for(lambda: not scheduler.running)
    assert _composed(calls) == ["compose 2026-11-12"]
    assert scheduler.status()["last_cycle"]["result"] == "ok"


def test_a_failed_brief_says_why_and_can_be_asked_for_again(engine) -> None:
    calls: list[str] = []

    def fails():
        calls.append("compose")
        raise RuntimeError("the model did not answer")

    scheduler = _scheduler(engine, calls, Clock(NOON), compose=fails)
    scheduler.request_brief()
    assert _wait_for(lambda: not scheduler.running)
    assert "the model did not answer" in scheduler.brief_problem(TODAY)
    # Before the brief time the checks every 30 minutes do nothing, so the reason must not promise the next.
    assert "after the brief time" in scheduler.brief_problem(TODAY)
    assert scheduler.brief_problem(datetime(2026, 11, 13, tzinfo=UTC).date()) is None
    assert scheduler.brief_coming() is False
    assert calls.count("compose") == 1  # it does not try again by itself in a circle
    assert scheduler.request_brief() is True
    assert _wait_for(lambda: not scheduler.running)


def test_a_reset_forgets_the_request(engine) -> None:
    calls: list[str] = []
    scheduler = _with_composer(engine, calls)
    with scheduler.held_for_reset() as held:
        assert held
        assert scheduler.request_brief() is False
    assert scheduler.brief_coming() is False
    assert calls == []


def test_a_stop_does_not_start_a_collection_for_a_waiting_request(engine) -> None:
    calls: list[str] = []
    scheduler = _with_composer(engine, calls)
    assert scheduler._acquire(0)
    scheduler.request_brief()
    scheduler._stop_event.set()
    scheduler._release()
    assert not scheduler.running and calls == []


def _client(engine, scheduler, monkeypatch, ready: bool = True) -> TestClient:
    """An app with the brief addresses at noon of the test day."""
    def require_ready(engine, settings):
        if not ready:
            raise HTTPException(status_code=409, detail="Spyglass still needs a source.")

    monkeypatch.setattr(briefs_api, "local_today", lambda settings: TODAY)
    monkeypatch.setattr(briefs_api, "require_ready", require_ready)
    app = FastAPI()
    app.include_router(briefs_api.router)
    app.state.engine, app.state.settings = engine, make_settings(radar_timezone="UTC")
    app.state.radar_scheduler = scheduler
    return TestClient(app)


def test_today_says_whether_the_brief_is_on_its_way(engine, monkeypatch) -> None:
    calls: list[str] = []
    legacy, started, release = _paused(calls)
    scheduler = _with_composer(engine, calls, legacy=legacy)
    _add_brief(engine, "2026-11-09")
    with _client(engine, scheduler, monkeypatch) as client:
        status = client.get("/today").json()["status"]
        assert (status["has_today"], status["brief_coming"], status["brief_problem"]) == (False, False, None)
        assert client.post("/briefs/request").json() == {"started": True, "brief_coming": True}
        assert started.wait(5)
        assert client.get("/today").json()["status"]["brief_coming"] is True
        assert client.post("/briefs/request").json() == {"started": False, "brief_coming": True}
        release.set()
        assert _wait_for(lambda: not scheduler.running)
        status = client.get("/today").json()["status"]
        assert (status["has_today"], status["brief_coming"]) == (True, False)
        assert client.post("/briefs/request").json() == {"started": False, "brief_coming": False}
    assert calls.count("legacy") == 1


def test_today_gives_the_reason_of_a_failed_try(engine, monkeypatch) -> None:
    def fails():
        raise RuntimeError("the model did not answer")

    scheduler = _scheduler(engine, [], Clock(NOON), compose=fails)
    scheduler.run_cycle("catch-up", compose=True)
    with _client(engine, scheduler, monkeypatch) as client:
        assert "the model did not answer" in client.get("/today").json()["status"]["brief_problem"]


def test_a_request_needs_a_scheduler_and_a_finished_set_up(engine, monkeypatch) -> None:
    with _client(engine, None, monkeypatch) as client:
        assert client.get("/today").json()["status"]["brief_coming"] is False
        assert client.post("/briefs/request").status_code == 503
    asked: list[int] = []
    scheduler = SimpleNamespace(request_brief=lambda: asked.append(1), brief_coming=lambda: False,
                                brief_problem=lambda day: None)
    with _client(engine, scheduler, monkeypatch, ready=False) as client:
        assert client.post("/briefs/request").status_code == 409
    assert asked == []
