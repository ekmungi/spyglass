# ruff: noqa: F811
"""Tests for the set-up state: an AI engine, a profile and a source, and what flips each."""

import copy

from sqlmodel import Session, select

from spyglass_service.models import Feed
from spyglass_service.radar.api import setup as setup_api
from spyglass_service.radar.models import RadarDoc, WatchEntity, dumps
from spyglass_service.radar.profile_defaults import profile_complete
from spyglass_service.radar.setup_state import missing_sentence, setup_state

from .profile_support import SAMPLE_PROFILE, store_sample_profile, with_secrets
from .test_assist_support import clean_assist_env, empty_db as db, make_settings  # noqa: F401

REAL_SETUP_STATE = True
KEYS = {"assistant_engine", "judging_engine", "introduced", "areas", "profile", "sources", "ready", "missing"}


def _add_feed(engine, *, enabled: bool = True) -> None:
    """Store one feed."""
    with Session(engine) as session:
        session.add(Feed(feed_url="https://example.test/feed.xml", name="Example", kind="rss",
                         added_via="manual", enabled=enabled))
        session.commit()


def test_an_empty_database_is_not_ready_and_lists_every_step(tmp_path, db) -> None:
    state = setup_state(db, make_settings(tmp_path))
    assert set(state) == KEYS
    assert state["ready"] is False
    assert state["missing"] == ["engine", "introduction", "areas", "sources"]
    assert not any(state[k] for k in ("assistant_engine", "judging_engine", "introduced", "areas", "profile",
                                      "sources"))


def test_a_key_for_a_judging_engine_flips_both_engine_keys(tmp_path, db) -> None:
    state = setup_state(db, with_secrets(make_settings(tmp_path), openrouter_api_key="sk-or-test"))
    assert state["judging_engine"] and state["assistant_engine"]
    assert state["missing"] == ["introduction", "areas", "sources"]


def test_an_engine_that_cannot_judge_flips_only_the_assistant_key(tmp_path, db) -> None:
    state = setup_state(db, with_secrets(make_settings(tmp_path), anthropic_api_key="sk-ant-test"))
    assert state["assistant_engine"] is True and state["judging_engine"] is False
    assert state["missing"] == ["engine", "introduction", "areas", "sources"]


def test_only_a_complete_profile_counts(tmp_path, db) -> None:
    settings = make_settings(tmp_path)
    store_sample_profile(db, {"statement": "I follow AI.", "sections": []})
    assert setup_state(db, settings)["profile"] is False
    store_sample_profile(db, {"sections": SAMPLE_PROFILE["sections"]})
    assert setup_state(db, settings)["profile"] is False
    store_sample_profile(db)
    state = setup_state(db, settings)
    assert state["profile"] is True and state["missing"] == ["engine", "sources"]


def test_introducing_yourself_and_having_an_area_are_two_separate_steps(tmp_path, db) -> None:
    settings = make_settings(tmp_path)
    store_sample_profile(db, {"statement": "I follow AI.", "sections": []})
    state = setup_state(db, settings)
    assert (state["introduced"], state["areas"], state["profile"]) == (True, False, False)
    assert state["missing"] == ["engine", "areas", "sources"]
    store_sample_profile(db, {"statement": "  ", "sections": SAMPLE_PROFILE["sections"]})
    state = setup_state(db, settings)
    assert (state["introduced"], state["areas"], state["profile"]) == (False, True, False)
    assert state["missing"] == ["engine", "introduction", "sources"]
    store_sample_profile(db)
    state = setup_state(db, settings)
    assert (state["introduced"], state["areas"], state["profile"]) == (True, True, True)


def test_a_section_without_a_key_is_not_an_area(tmp_path, db) -> None:
    store_sample_profile(db, {"statement": "I follow AI.", "sections": [{"label": "No key"}]})
    assert setup_state(db, make_settings(tmp_path))["areas"] is False


def test_the_sentence_for_the_reader_names_the_two_new_steps_in_plain_words() -> None:
    sentence = missing_sentence(["engine", "introduction", "areas", "sources"])
    assert sentence == ("Spyglass is not set up yet. Still needed: an AI engine (Settings, AI engines); "
                        "introduce yourself on the Profile page; at least one area of interest on the "
                        "Following page; at least one source (the Following page).")
    assert missing_sentence(["areas"]) == ("Spyglass is not set up yet. Still needed: "
                                           "at least one area of interest on the Following page.")


def test_profile_complete_needs_a_statement_and_a_section() -> None:
    assert profile_complete(copy.deepcopy(SAMPLE_PROFILE))
    assert not profile_complete(None) and not profile_complete({})
    assert not profile_complete({**SAMPLE_PROFILE, "statement": "  "})
    assert not profile_complete({**SAMPLE_PROFILE, "sections": []})


def test_an_enabled_feed_is_a_source_and_a_switched_off_one_is_not(tmp_path, db) -> None:
    settings = make_settings(tmp_path)
    _add_feed(db, enabled=False)
    assert setup_state(db, settings)["sources"] is False
    with Session(db) as session:
        feed = session.exec(select(Feed)).one()
        feed.enabled = True
        session.add(feed)
        session.commit()
    assert setup_state(db, settings)["sources"] is True


def test_a_watch_entry_is_a_source_only_while_it_is_followed(tmp_path, db) -> None:
    settings = make_settings(tmp_path)
    with Session(db) as session:
        session.add(WatchEntity(name="Acme Imaging", status="suggested"))
        session.commit()
    assert setup_state(db, settings)["sources"] is False
    with Session(db) as session:
        session.add(WatchEntity(name="Beta Labs", status="active"))
        session.commit()
    assert setup_state(db, settings)["sources"] is True


def test_a_followed_subject_is_a_source_unless_paused(tmp_path, db) -> None:
    settings = make_settings(tmp_path)
    track = {"id": 1, "label": "Endoscopy AI", "query": '"endoscopy AI"', "section": "health",
             "kind": "topic", "active": False}
    with Session(db) as session:
        session.add(RadarDoc(key="tracks", body=dumps({"next_id": 2, "tracks": [track]})))
        session.commit()
    assert setup_state(db, settings)["sources"] is False
    with Session(db) as session:
        row = session.get(RadarDoc, "tracks")
        row.body = dumps({"next_id": 2, "tracks": [{**track, "active": True}]})
        session.add(row)
        session.commit()
    assert setup_state(db, settings)["sources"] is True


def test_a_from_you_channel_counts_only_with_its_secrets(tmp_path, db) -> None:
    assert setup_state(db, make_settings(tmp_path, slack_capture_channel="C123"))["sources"] is False
    assert setup_state(db, with_secrets(make_settings(tmp_path), slack_bot_token="xoxb-test"))["sources"] is False
    both = with_secrets(make_settings(tmp_path, slack_capture_channel="C123"), slack_bot_token="xoxb-test")
    assert setup_state(db, both)["sources"] is True
    mail = with_secrets(make_settings(tmp_path, gmail_address="reader@example.org"),
                        gmail_app_password="app-password")
    assert setup_state(db, mail)["sources"] is True


def test_everything_in_place_is_ready(tmp_path, db) -> None:
    store_sample_profile(db)
    _add_feed(db)
    state = setup_state(db, with_secrets(make_settings(tmp_path), openrouter_api_key="sk-or-test"))
    assert state["ready"] is True and state["missing"] == []


def test_the_setup_address_returns_the_same_dict(tmp_path, db) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(setup_api.router, prefix="/api/radar")
    app.state.engine, app.state.settings = db, make_settings(tmp_path)
    with TestClient(app) as client:
        response = client.get("/api/radar/setup")
    assert response.status_code == 200
    assert response.json() == setup_state(db, app.state.settings)
