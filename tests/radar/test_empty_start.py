# ruff: noqa: F811
"""Tests for a fresh install: no built-in profile, nothing runs until set up, links still stored."""

import logging
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from spyglass_service.models import Feed
from spyglass_service.radar import capture as capture_mod
from spyglass_service.radar.api import assist as assist_api
from spyglass_service.radar.api import briefs as briefs_api
from spyglass_service.radar.api import profile as profile_api
from spyglass_service.radar.api import sources as sources_api
from spyglass_service.radar.api import watch as watch_api
from spyglass_service.radar.assist.registry import list_engines
from spyglass_service.radar.llm_chain import provider_order
from spyglass_service.radar.profile import get_profile
from spyglass_service.radar.profile_defaults import load_profile
from spyglass_service.radar.scheduler import RadarScheduler
from spyglass_service.radar.sources.news_search import collect_news, topic_queries
from spyglass_service.radar.watch import registry as watch_registry

from .profile_support import store_sample_profile, with_secrets
from .test_assist_support import clean_assist_env, empty_db as db, make_settings  # noqa: F401

REAL_SETUP_STATE = True
NO_ENGINE = "No AI engine is set up yet. Add one in Settings, AI engines."
STAGES = ("legacy", "radar", "raindrop", "embed", "pipeline", "watch", "compose")


def _app(engine, settings, *routers, scheduler=None) -> FastAPI:
    """A small app mounting `routers` under /api/radar."""
    app = FastAPI()
    for router in routers:
        app.include_router(router, prefix="/api/radar")
    app.state.engine, app.state.settings = engine, settings
    app.state.radar_scheduler = scheduler
    return app


def _scheduler(engine, settings, calls: list[str]) -> RadarScheduler:
    """A scheduler whose stages only record their names."""
    def stage(name):
        def run():
            calls.append(name)
            return {"n": 1}
        return run

    return RadarScheduler(engine, settings, lambda: object(),
                          stages={name: stage(name) for name in STAGES})


def test_nothing_stored_means_no_profile(tmp_path, db) -> None:
    with Session(db) as session:
        assert load_profile(session) is None
        assert get_profile(session) is None


def test_the_profile_address_answers_with_a_null_profile(tmp_path, db) -> None:
    app = _app(db, make_settings(tmp_path), profile_api.router)
    with TestClient(app) as client:
        response = client.get("/api/radar/profile")
    assert response.status_code == 200
    assert response.json()["profile"] is None
    assert response.json()["examples"] == {"liked": [], "disliked": []}


def test_the_watch_page_lists_no_sections_without_a_profile(tmp_path, db) -> None:
    with Session(db) as session:
        assert watch_registry.grouped(session)["sections"] == []


def test_no_news_query_is_built_without_a_profile(tmp_path, db) -> None:
    assert topic_queries(None) == []

    def fetch(_url):
        raise AssertionError("a search was made with no query to make")

    assert collect_news(db, make_settings(tmp_path), fetch=fetch, pause=0) == 0


def test_a_scheduled_cycle_does_not_run_and_logs_one_line(tmp_path, db, caplog) -> None:
    calls: list[str] = []
    scheduler = _scheduler(db, make_settings(tmp_path), calls)
    with caplog.at_level(logging.INFO, logger="spyglass_service.radar.scheduler"):
        scheduler._scheduled_cycle()
    assert calls == []
    assert [r.getMessage() for r in caplog.records if "not set up" in r.getMessage()] != []
    assert len([r for r in caplog.records if "not set up" in r.getMessage()]) == 1


def test_the_daily_brief_and_the_catch_up_do_not_run(tmp_path, db, caplog) -> None:
    calls: list[str] = []
    scheduler = _scheduler(db, make_settings(tmp_path), calls)
    with caplog.at_level(logging.INFO, logger="spyglass_service.radar.scheduler"):
        scheduler._daily_brief()
        assert scheduler.catchup() is False
    assert calls == []
    assert len([r for r in caplog.records if "not set up" in r.getMessage()]) == 2
    assert scheduler.status()["last_brief"]["result"] == "skipped"


def test_the_first_collection_starts_by_itself_once_the_last_step_is_done(tmp_path, db) -> None:
    calls: list[str] = []
    settings = with_secrets(make_settings(tmp_path), openrouter_api_key="sk-or-test")
    scheduler = _scheduler(db, settings, calls)
    store_sample_profile(db)
    assert scheduler.check_setup() is False  # still no source; this is the first look
    assert calls == []
    with Session(db) as session:
        session.add(Feed(feed_url="https://example.test/f.xml", name="F", kind="rss",
                         added_via="manual"))
        session.commit()
    assert scheduler.check_setup() is True
    for _ in range(100):
        if "compose" not in calls and scheduler.running is False and calls:
            break
        scheduler._stop_event.wait(0.05)
    assert "radar" in calls
    assert scheduler.check_setup() is False  # already ready: nothing more to start


def test_a_set_up_start_leaves_the_normal_rhythm_alone(tmp_path, db) -> None:
    calls: list[str] = []
    store_sample_profile(db)
    with Session(db) as session:
        session.add(Feed(feed_url="https://example.test/f.xml", name="F", kind="rss",
                         added_via="manual"))
        session.commit()
    scheduler = _scheduler(db, with_secrets(make_settings(tmp_path), openrouter_api_key="sk-or-test"), calls)
    assert scheduler.check_setup() is False and calls == []


def test_collect_and_compose_answer_409_naming_the_missing_steps(tmp_path, db) -> None:
    settings = make_settings(tmp_path)
    scheduler = SimpleNamespace(start_cycle_in_background=lambda *a, **k: True)
    app = _app(db, settings, sources_api.router, briefs_api.router, scheduler=scheduler)
    with TestClient(app) as client:
        collect = client.post("/api/radar/collect")
        brief = client.post("/api/radar/briefs/generate", json={})
    for response in (collect, brief):
        assert response.status_code == 409
        detail = response.json()["detail"]
        assert "AI engine" in detail and "profile" in detail and "source" in detail


def test_a_link_sent_in_is_still_stored_when_nothing_is_set_up(tmp_path, db, monkeypatch) -> None:
    monkeypatch.setattr(capture_mod, "_resolve", lambda host: ["93.184.216.34"])
    monkeypatch.setattr(capture_mod, "_default_title", lambda url: "Fetched title")
    app = _app(db, make_settings(tmp_path), sources_api.router)
    with TestClient(app) as client:
        response = client.post("/api/radar/capture", json={"url": "https://example.com/a"})
    assert response.status_code == 200
    assert response.json()["url"] == "https://example.com/a"


@pytest.mark.parametrize("path, body", [
    ("/api/radar/watch/discover", {"topic": "endoscopy AI"}),
    ("/api/radar/threads/1/messages", {"content": "Hello"}),
])
def test_ai_backed_addresses_answer_409_when_no_engine_can_answer(
        tmp_path, db, path, body) -> None:
    from spyglass_service.radar.models import AssistThread

    with Session(db) as session:
        session.add(AssistThread(id=1))
        session.commit()
    app = _app(db, make_settings(tmp_path), watch_api.router, assist_api.router)
    with TestClient(app) as client:
        response = client.post(path, json=body)
    assert response.status_code == 409
    assert response.json()["detail"] == NO_ENGINE


def test_the_watch_review_answers_409_when_no_engine_can_answer(tmp_path, db) -> None:
    app = _app(db, make_settings(tmp_path), watch_api.router)
    with TestClient(app) as client:
        response = client.post("/api/radar/watch/review")
    assert response.status_code == 409 and response.json()["detail"] == NO_ENGINE


def test_every_engine_row_says_whether_it_can_judge(tmp_path, db) -> None:
    rows = {r["id"]: r for r in list_engines(make_settings(tmp_path), None)}
    assert all(isinstance(r["can_judge"], bool) for r in rows.values())
    judging = {i for i, r in rows.items() if r["can_judge"]}
    assert judging == {"openrouter", "claude_code", "gemini", "antigravity"}
    assert not rows["anthropic"]["can_judge"] and not rows["ollama"]["can_judge"]


def test_an_unchosen_judging_engine_is_the_first_ready_one_in_the_chains_order(tmp_path) -> None:
    only_gemini = with_secrets(make_settings(tmp_path), gemini_api_key="g-test")
    assert provider_order(only_gemini)[0] == "gemini"
    both = with_secrets(make_settings(tmp_path), gemini_api_key="g-test",
                        openrouter_api_key="sk-or-test")
    assert provider_order(both)[0] == "openrouter"
    assert provider_order(make_settings(tmp_path))[0] == "openrouter"


def test_an_explicit_judging_choice_is_kept_even_when_another_engine_is_ready(tmp_path) -> None:
    settings = with_secrets(make_settings(tmp_path, radar_llm_provider="openrouter"),
                            gemini_api_key="g-test")
    assert provider_order(settings)[0] == "openrouter"


def test_get_profile_with_no_profile_is_safe_for_the_callers(tmp_path, db) -> None:
    """Callers of the profile treat a missing one as empty instead of raising."""
    from spyglass_service.radar.profile import profile_prompt_block, section_keys
    from spyglass_service.radar.tracks import validate_section, TrackError

    with Session(db) as session:
        assert section_keys(get_profile(session)) == []
        assert "(none)" in profile_prompt_block(get_profile(session), None)
        with pytest.raises(TrackError):
            validate_section(session, "models")


def test_the_first_save_on_an_empty_database_is_version_one(tmp_path, db) -> None:
    from spyglass_service.radar.profile import save_profile

    from .profile_support import SAMPLE_PROFILE

    with Session(db) as session:
        assert save_profile(session, SAMPLE_PROFILE)["version"] == 1
        assert get_profile(session)["statement"] == SAMPLE_PROFILE["statement"]
