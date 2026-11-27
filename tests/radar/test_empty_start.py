# ruff: noqa: F811
"""Tests for a fresh install: no built-in profile, nothing runs until set up, links still stored."""

import logging
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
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
from spyglass_service.radar.sources.news_search import collect_news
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
                         added_via="manual", areas='["*"]'))
        session.commit()
    assert scheduler.check_setup() is True
    for _ in range(100):
        if scheduler.running is False and calls:
            break
        scheduler._stop_event.wait(0.05)
    assert "radar" in calls
    # The first collection ends with the first brief, so the reader does not wait for the brief time.
    assert calls[-1] == "compose" and scheduler.status()["last_brief"] is not None
    assert scheduler.check_setup() is False  # already ready: nothing more to start


def test_a_set_up_start_leaves_the_normal_rhythm_alone(tmp_path, db) -> None:
    calls: list[str] = []
    store_sample_profile(db)
    with Session(db) as session:
        session.add(Feed(feed_url="https://example.test/f.xml", name="F", kind="rss",
                         added_via="manual", areas='["*"]'))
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
        assert "AI engine" in detail and "introduce yourself" in detail
        assert "area of interest" in detail and "source" in detail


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


def _claude_row(settings) -> dict:
    """The privacy listing's row for Claude Code."""
    from spyglass_service.radar.egress_destinations import destinations_for

    return next(r for r in destinations_for(settings) if r["key"] == "claude_code")


def test_the_privacy_listing_shows_claude_code_when_it_is_the_implicit_judge(
        tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("spyglass_service.radar.llm_chain._find_claude", lambda s: "claude")
    # Installed alone is not enough: nothing is sent to it until the reader switches it on.
    assert _claude_row(make_settings(tmp_path))["enabled"] is False
    assert _claude_row(make_settings(tmp_path, assist_claude_code_enabled=True))["enabled"] is True


def test_the_privacy_listing_follows_the_fallback_list_and_an_explicit_choice(
        tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("spyglass_service.radar.llm_chain._find_claude", lambda s: "claude")
    chosen = make_settings(tmp_path, radar_llm_provider="openrouter")
    assert _claude_row(chosen)["enabled"] is False
    with_fallback = make_settings(tmp_path, radar_llm_provider="openrouter",
                                  radar_llm_fallback="claude_code")
    assert _claude_row(with_fallback)["enabled"] is True


def test_an_engine_in_cooldown_still_counts_as_set_up(tmp_path, db) -> None:
    """One failed call pauses a provider for a while; that must not turn Spyglass back to "not set up"."""
    from spyglass_service.radar import llm_chain
    from spyglass_service.radar.setup_state import require_judging_engine, setup_state

    settings = with_secrets(make_settings(tmp_path), openrouter_api_key="sk-or-test")
    llm_chain.COOLDOWNS.mark("openrouter", "Out of credit.")
    assert setup_state(db, settings)["judging_engine"] is True
    require_judging_engine(settings)  # raises nothing
    with pytest.raises(HTTPException):
        require_judging_engine(make_settings(tmp_path))  # no engine configured at all


def test_the_first_collection_waits_for_a_running_cycle_instead_of_being_lost(tmp_path, db) -> None:
    """When the last step is done while a cycle runs, the first collection starts after it ends."""
    calls: list[str] = []
    scheduler = _scheduler(db, with_secrets(make_settings(tmp_path), openrouter_api_key="sk-or-test"),
                           calls)
    store_sample_profile(db)
    assert scheduler.check_setup() is False  # not ready: no source yet
    with Session(db) as session:
        session.add(Feed(feed_url="https://example.test/g.xml", name="G", kind="rss",
                         added_via="manual", areas='["*"]'))
        session.commit()
    assert scheduler._cycle_lock.acquire(blocking=False)
    try:
        assert scheduler.check_setup() is False  # ready, but a cycle is running
    finally:
        scheduler._cycle_lock.release()
    assert scheduler.check_setup() is True  # still pending, so it starts now
    for _ in range(100):
        if "radar" in calls and not scheduler.running:
            break
        scheduler._stop_event.wait(0.05)
    assert "radar" in calls
    assert scheduler.check_setup() is False


def _records_loop(monkeypatch, target: str) -> list[bool]:
    """Replace a set-up check with one that notes whether it ran on the event loop's thread."""
    import asyncio

    seen: list[bool] = []

    def check(*_args, **_kwargs):
        """Record whether an event loop is running in this thread, then allow the request."""
        try:
            asyncio.get_running_loop()
            seen.append(True)
        except RuntimeError:
            seen.append(False)

    monkeypatch.setattr(target, check)
    return seen


def test_the_brief_address_checks_set_up_off_the_event_loop(tmp_path, db, monkeypatch) -> None:
    seen = _records_loop(monkeypatch, "spyglass_service.radar.api.briefs.require_ready")
    monkeypatch.setattr("spyglass_service.radar.api.briefs.compose_brief",
                        lambda *a, **k: {"ok": True})
    state = SimpleNamespace(ensure_index=lambda: None)
    app = _app(db, make_settings(tmp_path), briefs_api.router)
    app.state.service_state = state
    with TestClient(app) as client:
        assert client.post("/api/radar/briefs/generate", json={}).status_code == 200
    assert seen == [False]


def test_the_message_address_checks_engines_off_the_event_loop(tmp_path, db, monkeypatch) -> None:
    from spyglass_service.radar.models import AssistThread

    seen = _records_loop(monkeypatch, "spyglass_service.radar.api.assist.require_assistant_engine")
    monkeypatch.setattr("spyglass_service.radar.api.assist.threads.run_turn",
                        lambda *a, **k: (e for e in [{"type": "done"}]))
    with Session(db) as session:
        session.add(AssistThread(id=1))
        session.commit()
    app = _app(db, make_settings(tmp_path), assist_api.router)
    with TestClient(app) as client:
        client.post("/api/radar/threads/1/messages", json={"content": "Hello"})
    assert seen == [False]


def test_the_follow_error_asks_for_a_profile_only_when_there_is_no_section(tmp_path, db) -> None:
    from spyglass_service.radar.tracks import TrackError, validate_section

    with Session(db) as session:
        with pytest.raises(TrackError, match="no sections yet") as none:
            validate_section(session, "health")
        assert "Profile page" in str(none.value)
    store_sample_profile(db)
    with Session(db) as session:
        with pytest.raises(TrackError, match="unknown section") as wrong:
            validate_section(session, "nowhere")
        assert "Profile" not in str(wrong.value)
    store_sample_profile(db, {"statement": "I follow AI.", "sections": []})
    with Session(db) as session:
        with pytest.raises(TrackError, match="no sections yet"):
            validate_section(session, "health")
