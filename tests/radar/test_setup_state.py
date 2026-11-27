# ruff: noqa: F811
"""Tests for the set-up state: an AI engine, a profile and a source for an area, and what flips each."""

import copy
import json

from sqlmodel import Session

from spyglass_service.feed_registry import add_builtin_source
from spyglass_service.models import Feed
from spyglass_service.radar.api import setup as setup_api
from spyglass_service.radar.models import RadarBrief, RadarDoc, WatchEntity, dumps
from spyglass_service.radar.profile_defaults import profile_complete
from spyglass_service.radar.setup_state import missing_sentence, setup_state

from .profile_support import SAMPLE_PROFILE, store_sample_profile, with_secrets
from .test_assist_support import clean_assist_env, empty_db as db, make_settings  # noqa: F401

REAL_SETUP_STATE = True
KEYS = {"assistant_engine", "judging_engine", "introduced", "areas", "profile", "sources", "ready", "missing"}


def _add_feed(engine, *, enabled: bool = True, areas: list[str] | None = None) -> None:
    """Store one feed; `areas` is its stored tie (None is not yet assigned)."""
    with Session(engine) as session:
        session.add(Feed(feed_url="https://example.test/feed.xml", name="Example", kind="rss",
                         added_via="manual", enabled=enabled,
                         areas=None if areas is None else json.dumps(areas)))
        session.commit()


def _add_brief(engine) -> None:
    """Store one brief, which marks an installation that already worked."""
    with Session(engine) as session:
        session.add(RadarBrief(day="2026-11-12", doc=dumps({})))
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
                        "Following page; at least one source for one of your areas (the Following page).")
    assert missing_sentence(["areas"]) == ("Spyglass is not set up yet. Still needed: "
                                           "at least one area of interest on the Following page.")


def test_profile_complete_needs_a_statement_and_a_section() -> None:
    assert profile_complete(copy.deepcopy(SAMPLE_PROFILE))
    assert not profile_complete(None) and not profile_complete({})
    assert not profile_complete({**SAMPLE_PROFILE, "statement": "  "})
    assert not profile_complete({**SAMPLE_PROFILE, "sections": []})


def test_a_feed_that_is_not_yet_assigned_is_not_a_source(tmp_path, db) -> None:
    store_sample_profile(db)
    _add_feed(db)
    assert setup_state(db, make_settings(tmp_path))["sources"] is False


def test_a_switched_off_feed_is_not_a_source(tmp_path, db) -> None:
    store_sample_profile(db)
    _add_feed(db, enabled=False, areas=["*"])
    assert setup_state(db, make_settings(tmp_path))["sources"] is False


def test_a_general_feed_is_a_source(tmp_path, db) -> None:
    _add_feed(db, areas=["*"])
    assert setup_state(db, make_settings(tmp_path))["sources"] is True


def test_a_feed_tied_to_an_existing_area_is_a_source(tmp_path, db) -> None:
    store_sample_profile(db)
    _add_feed(db, areas=["labs"])
    assert setup_state(db, make_settings(tmp_path))["sources"] is True


def test_a_feed_tied_only_to_an_area_that_no_longer_exists_is_not_a_source(tmp_path, db) -> None:
    store_sample_profile(db)
    _add_feed(db, areas=["gone"])
    assert setup_state(db, make_settings(tmp_path))["sources"] is False


def test_a_feed_tied_to_an_area_of_a_profile_without_areas_is_not_a_source(tmp_path, db) -> None:
    store_sample_profile(db, {"statement": "I follow AI.", "sections": []})
    _add_feed(db, areas=["labs"])
    assert setup_state(db, make_settings(tmp_path))["sources"] is False


def test_a_feed_with_one_existing_and_one_missing_area_is_a_source(tmp_path, db) -> None:
    store_sample_profile(db)
    _add_feed(db, areas=["gone", "health"])
    assert setup_state(db, make_settings(tmp_path))["sources"] is True


def test_an_enabled_built_in_entry_with_no_tie_is_general_and_a_source(tmp_path, db) -> None:
    with Session(db) as session:
        add_builtin_source(session, "hacker_news")
    assert setup_state(db, make_settings(tmp_path))["sources"] is True


def test_a_switched_off_built_in_entry_is_not_a_source(tmp_path, db) -> None:
    with Session(db) as session:
        feed = add_builtin_source(session, "hacker_news")
        feed.enabled = False
        session.add(feed)
        session.commit()
    assert setup_state(db, make_settings(tmp_path))["sources"] is False


def test_a_watch_entry_alone_is_not_a_source_even_while_it_is_followed(tmp_path, db) -> None:
    with Session(db) as session:
        session.add(WatchEntity(name="Acme Imaging", status="suggested"))
        session.add(WatchEntity(name="Beta Labs", status="active"))
        session.commit()
    assert setup_state(db, make_settings(tmp_path))["sources"] is False


def test_a_followed_subject_alone_is_not_a_source(tmp_path, db) -> None:
    track = {"id": 1, "label": "Endoscopy AI", "query": '"endoscopy AI"', "section": "health",
             "kind": "topic", "active": True}
    with Session(db) as session:
        session.add(RadarDoc(key="tracks", body=dumps({"next_id": 2, "tracks": [track]})))
        session.commit()
    assert setup_state(db, make_settings(tmp_path))["sources"] is False


def test_a_from_you_channel_alone_is_not_a_source(tmp_path, db) -> None:
    both = with_secrets(make_settings(tmp_path, slack_capture_channel="C123"), slack_bot_token="xoxb-test")
    assert setup_state(db, both)["sources"] is False


def test_a_brief_alone_is_not_a_source(tmp_path, db) -> None:
    _add_brief(db)
    assert setup_state(db, make_settings(tmp_path))["sources"] is False


def test_after_a_brief_an_unassigned_feed_is_a_source(tmp_path, db) -> None:
    _add_brief(db)
    _add_feed(db)
    assert setup_state(db, make_settings(tmp_path))["sources"] is True


def test_after_a_brief_a_switched_off_feed_is_not_a_source(tmp_path, db) -> None:
    _add_brief(db)
    _add_feed(db, enabled=False)
    assert setup_state(db, make_settings(tmp_path))["sources"] is False


def test_after_a_brief_a_followed_watch_entry_is_a_source(tmp_path, db) -> None:
    _add_brief(db)
    with Session(db) as session:
        session.add(WatchEntity(name="Acme Imaging", status="suggested"))
        session.commit()
    assert setup_state(db, make_settings(tmp_path))["sources"] is False
    with Session(db) as session:
        session.add(WatchEntity(name="Beta Labs", status="active"))
        session.commit()
    assert setup_state(db, make_settings(tmp_path))["sources"] is True


def test_after_a_brief_a_followed_subject_is_a_source(tmp_path, db) -> None:
    _add_brief(db)
    track = {"id": 1, "label": "Endoscopy AI", "query": '"endoscopy AI"', "section": "health",
             "kind": "topic", "active": False}
    with Session(db) as session:
        session.add(RadarDoc(key="tracks", body=dumps({"next_id": 2, "tracks": [track]})))
        session.commit()
    assert setup_state(db, make_settings(tmp_path))["sources"] is False
    with Session(db) as session:
        row = session.get(RadarDoc, "tracks")
        row.body = dumps({"next_id": 2, "tracks": [{**track, "active": True}]})
        session.add(row)
        session.commit()
    assert setup_state(db, make_settings(tmp_path))["sources"] is True


def test_after_a_brief_a_from_you_channel_is_a_source_only_with_its_secrets(tmp_path, db) -> None:
    _add_brief(db)
    assert setup_state(db, make_settings(tmp_path, slack_capture_channel="C123"))["sources"] is False
    both = with_secrets(make_settings(tmp_path, slack_capture_channel="C123"), slack_bot_token="xoxb-test")
    assert setup_state(db, both)["sources"] is True
    mail = with_secrets(make_settings(tmp_path, gmail_address="reader@example.org"),
                        gmail_app_password="app-password")
    assert setup_state(db, mail)["sources"] is True


def test_a_from_you_channel_counts_only_with_its_secrets(tmp_path) -> None:
    from spyglass_service.radar.setup_state import _from_you_channel

    assert _from_you_channel(make_settings(tmp_path, slack_capture_channel="C123")) is False
    assert _from_you_channel(with_secrets(make_settings(tmp_path), slack_bot_token="xoxb-test")) is False
    both = with_secrets(make_settings(tmp_path, slack_capture_channel="C123"), slack_bot_token="xoxb-test")
    assert _from_you_channel(both) is True
    mail = with_secrets(make_settings(tmp_path, gmail_address="reader@example.org"),
                        gmail_app_password="app-password")
    assert _from_you_channel(mail) is True


def test_everything_in_place_is_ready(tmp_path, db) -> None:
    store_sample_profile(db)
    _add_feed(db, areas=["labs"])
    state = setup_state(db, with_secrets(make_settings(tmp_path), openrouter_api_key="sk-or-test"))
    assert state["ready"] is True and state["missing"] == []


def test_a_feed_that_is_not_assigned_keeps_set_up_open(tmp_path, db) -> None:
    store_sample_profile(db)
    _add_feed(db)
    state = setup_state(db, with_secrets(make_settings(tmp_path), openrouter_api_key="sk-or-test"))
    assert state["ready"] is False and state["missing"] == ["sources"]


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
