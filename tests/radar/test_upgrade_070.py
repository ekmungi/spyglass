"""The upgrade step: what an existing data folder keeps when the built-in searches become sources."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from spyglass_service.app import create_app
from spyglass_service.collectors.base import CollectedItem
from spyglass_service.config import Settings
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.ingest import store_items
from spyglass_service.models import Feed
from spyglass_service.radar import tracks, upgrade_070
from spyglass_service.radar.models import RadarDoc, dumps, loads
from spyglass_service.radar.profile import profile_complete, validate_profile
from spyglass_service.radar.profile_defaults import PROFILE_KEY, load_profile
from spyglass_service.radar.sources.news_search import query_from_name
from spyglass_service.radar.upgrade_070 import OLD_HN_SEARCH, run_upgrade_070

from .test_sources_support import make_engine, make_settings

CUSTOM_PROFILE = {
    "version": 3,
    "statement": "A reader of space news.",
    "sections": [
        {"key": "launch", "label": "Launches", "description": "Rockets."},
        {"key": "science", "label": "Science", "description": "Missions."},
    ],
    "topics": [
        {"name": "Reusable rockets", "section": "science"},
        {"name": "Lunar landers"},
        {"name": "Asteroid mining", "section": "gone"},
    ],
    "avoid": [],
}


@pytest.fixture
def engine(tmp_path):
    """A bare migrated database (no profile, no feed, no item)."""
    engine = make_engine(tmp_path)
    yield engine
    engine.dispose()


def add_item(engine) -> None:
    """Store one item, which makes the folder an existing one."""
    store_items(engine, [CollectedItem("rss", "1", "A story", "https://x.example/1")])


def store_profile(engine, doc: dict) -> None:
    """Store `doc` as the profile document."""
    with Session(engine) as session:
        session.add(RadarDoc(key=PROFILE_KEY, body=dumps(doc)))
        session.commit()


def snapshot(engine) -> tuple:
    """Everything the step may change: documents and feeds."""
    with Session(engine) as session:
        docs = sorted((d.key, d.body) for d in session.exec(select(RadarDoc)).all())
        feeds = sorted((f.kind, f.feed_url, f.enabled, f.search_text)
                       for f in session.exec(select(Feed)).all())
    return docs, feeds


def feeds_by_kind(engine) -> dict[str, Feed]:
    """The feed rows by kind."""
    with Session(engine) as session:
        return {f.kind: f for f in session.exec(select(Feed)).all()}


def test_a_folder_with_items_and_no_profile_gets_the_old_profile_the_sources_and_the_subjects(
    engine,
) -> None:
    add_item(engine)
    result = run_upgrade_070(engine, make_settings())
    assert result == {
        "ran": True, "profile_written": True,
        "sources_added": ["hacker_news", "community_papers"],
        "subjects_added": result["subjects_added"], "subjects_skipped": [],
        "codex_switched_off": False,
    }
    with Session(engine) as session:
        profile = load_profile(session)
    assert len(profile["sections"]) == 6 and len(profile["topics"]) == 8
    assert profile_complete(profile) and validate_profile(profile)
    assert profile["statement"].startswith("Someone who follows AI closely")
    feeds = feeds_by_kind(engine)
    assert feeds["hacker_news"].enabled and feeds["community_papers"].enabled
    assert feeds["hacker_news"].search_text == OLD_HN_SEARCH
    assert feeds["community_papers"].search_text == ""
    found = tracks.list_tracks(engine)
    assert len(found) == 8 and result["subjects_added"] == [t["label"] for t in reversed(found)]
    by_label = {t["label"]: t for t in found}
    for topic in profile["topics"]:
        track = by_label[topic["name"]]
        assert track["query"] == query_from_name(topic["name"])
        assert track["section"] == topic["section"] and track["active"] and not track["topic_added"]


def test_a_stored_profile_is_kept_and_the_sources_and_subjects_are_still_added(engine) -> None:
    add_item(engine)
    store_profile(engine, CUSTOM_PROFILE)
    before = json.dumps(CUSTOM_PROFILE, sort_keys=True)
    result = run_upgrade_070(engine, make_settings())
    assert result["ran"] and result["profile_written"] is False
    assert result["sources_added"] == ["hacker_news", "community_papers"]
    with Session(engine) as session:
        assert json.dumps(load_profile(session), sort_keys=True) == before
    by_label = {t["label"]: t for t in tracks.list_tracks(engine)}
    # The topic's own section; the first section when the topic has none or an unknown one.
    assert by_label["Reusable rockets"]["section"] == "science"
    assert by_label["Lunar landers"]["section"] == "launch"
    assert by_label["Asteroid mining"]["section"] == "launch"
    assert by_label["Lunar landers"]["query"] == '"Lunar landers"'


@pytest.mark.parametrize("stored", [
    {"version": 4, "statement": "Only a statement."},
    {"version": 2, "statement": "Empty sections.", "sections": [], "topics": []},
])
def test_a_stored_profile_without_sections_counts_as_no_profile(engine, stored) -> None:
    """Release 0.43.0 judged on its built-in profile whenever the stored one had no sections."""
    add_item(engine)
    store_profile(engine, stored)
    result = run_upgrade_070(engine, make_settings())
    assert result["profile_written"] is True and len(result["subjects_added"]) == 8
    with Session(engine) as session:
        profile = load_profile(session)
    assert profile["statement"].startswith("Someone who follows AI closely")
    assert len(profile["sections"]) == 6 and stored["statement"] not in dumps(profile)


def test_a_folder_that_has_only_a_feed_is_an_existing_folder(engine) -> None:
    with Session(engine) as session:
        session.add(Feed(feed_url="https://f.example/feed", name="F", kind="rss", added_via="manual"))
        session.commit()
    assert run_upgrade_070(engine, make_settings())["ran"] is True


def test_a_topic_that_cannot_be_a_subject_is_skipped_and_the_rest_of_the_step_finishes(
    engine, caplog
) -> None:
    add_item(engine)
    store_profile(engine, {**CUSTOM_PROFILE, "topics": [
        {"name": "badname", "section": "launch"},
        "not a dict",
        {"name": "", "section": "launch"},
        {"name": 42},
        {"name": "Reusable rockets", "section": "science"},
    ]})
    with caplog.at_level("WARNING", logger="spyglass_service.radar.upgrade_070"):
        result = run_upgrade_070(engine, make_settings())
    assert result["ran"] and result["sources_added"] == ["hacker_news", "community_papers"]
    assert result["subjects_added"] == ["Reusable rockets"]
    assert len(result["subjects_skipped"]) == 4 and "not a dict" in result["subjects_skipped"]
    assert len([r for r in caplog.records if "skipped" in r.getMessage().lower()]) == 4
    assert [t["label"] for t in tracks.list_tracks(engine)] == ["Reusable rockets"]
    with Session(engine) as session:
        marker = loads(session.get(RadarDoc, upgrade_070.UPGRADE_KEY).body, {})
    assert marker["subjects_skipped"] == result["subjects_skipped"]
    assert run_upgrade_070(engine, make_settings())["ran"] is False


def test_an_entry_or_a_followed_subject_that_is_already_there_is_not_doubled(engine) -> None:
    from spyglass_service.feed_registry import add_builtin_source

    add_item(engine)
    store_profile(engine, CUSTOM_PROFILE)
    with Session(engine) as session:
        add_builtin_source(session, "hacker_news")
    tracks.create_track(engine, label="reusable ROCKETS!", query="q", section="launch", kind="topic")
    result = run_upgrade_070(engine, make_settings())
    assert result["sources_added"] == ["community_papers"]
    assert feeds_by_kind(engine)["hacker_news"].search_text == ""
    assert len(tracks.list_tracks(engine)) == 3 and len(result["subjects_added"]) == 2


def test_an_empty_folder_gets_nothing_and_never_runs_the_step_later(engine) -> None:
    assert run_upgrade_070(engine, make_settings()) == {
        "ran": False, "profile_written": False, "sources_added": [], "subjects_added": [],
        "subjects_skipped": [], "codex_switched_off": False}
    with Session(engine) as session:
        assert load_profile(session) is None and session.exec(select(Feed)).all() == []
    assert tracks.list_tracks(engine) == []
    # The folder began empty, so a reader's later work must not bring the old profile in.
    add_item(engine)
    assert run_upgrade_070(engine, make_settings())["ran"] is False
    with Session(engine) as session:
        assert load_profile(session) is None and session.exec(select(Feed)).all() == []


def test_a_second_run_changes_nothing(engine) -> None:
    add_item(engine)
    assert run_upgrade_070(engine, make_settings())["ran"] is True
    after_first = snapshot(engine)
    assert run_upgrade_070(engine, make_settings()) == {
        "ran": False, "profile_written": False, "sources_added": [], "subjects_added": [],
        "subjects_skipped": [], "codex_switched_off": False}
    assert snapshot(engine) == after_first


def test_a_failure_inside_the_step_rolls_everything_back(engine, monkeypatch) -> None:
    add_item(engine)
    before = snapshot(engine)

    def fail(session, subjects):
        raise RuntimeError("disk full")

    monkeypatch.setattr(upgrade_070, "add_subjects", fail)
    with pytest.raises(RuntimeError, match="disk full"):
        run_upgrade_070(engine, make_settings())
    assert snapshot(engine) == before
    # The marker was not stored either, so the next start tries again and succeeds.
    monkeypatch.undo()
    assert run_upgrade_070(engine, make_settings())["ran"] is True


def test_a_codex_switch_stored_by_the_earlier_release_is_taken_back_once(engine, tmp_path) -> None:
    """The earlier release stored the switch but never ran Codex; it must not start by itself now."""
    from spyglass_service.radar.assist import registry

    assert upgrade_070.ENGINES_KEY == registry.DOC_KEY
    add_item(engine)
    stored = {"version": 1, "engines": {"codex_cli": {"enabled": True, "default_model": "default"},
                                        "claude_code": {"enabled": True}}}
    with Session(engine) as session:
        session.add(RadarDoc(key=registry.DOC_KEY, body=dumps(stored)))
        session.commit()
    settings = Settings(_env_file=None, data_dir=tmp_path, assist_codex_cli_enabled=True)
    assert run_upgrade_070(engine, settings)["codex_switched_off"] is True
    with Session(engine) as session:
        engines = loads(session.get(RadarDoc, registry.DOC_KEY).body, {})["engines"]
        assert engines["codex_cli"] == {"enabled": False, "default_model": "default"}
        assert engines["claude_code"] == {"enabled": True}
        # The reader switches it on again, knowingly: a later start leaves that alone.
        row = session.get(RadarDoc, registry.DOC_KEY)
        row.body = dumps(stored)
        session.add(row)
        session.commit()
    assert settings.assist_codex_cli_enabled is False
    assert json.loads(settings.overlay_path.read_text(encoding="utf-8"))["assist_codex_cli_enabled"] is False
    assert run_upgrade_070(engine, settings)["codex_switched_off"] is False
    with Session(engine) as session:
        assert loads(session.get(RadarDoc, registry.DOC_KEY).body, {})["engines"]["codex_cli"]["enabled"] is True


def test_a_folder_without_a_codex_switch_reports_none_taken_back(engine) -> None:
    add_item(engine)
    assert run_upgrade_070(engine, make_settings())["codex_switched_off"] is False


def test_the_marker_records_what_the_step_did(engine) -> None:
    add_item(engine)
    run_upgrade_070(engine, make_settings())
    with Session(engine) as session:
        marker = loads(session.get(RadarDoc, upgrade_070.UPGRADE_KEY).body, {})
    assert marker["profile_written"] is True and len(marker["subjects_added"]) == 8


def test_the_service_runs_the_step_at_start_before_anything_else_reads_the_folder(tmp_path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    seed = create_db_engine(settings.db_path)
    init_db(seed)
    add_item(seed)
    seed.dispose()
    with TestClient(create_app(settings, skip_startup_embed=True, radar=True)) as client:
        kinds = {f["kind"] for f in client.get("/api/feeds").json()}
        assert {"hacker_news", "community_papers"} <= kinds
        profile = client.get("/api/radar/profile").json()["profile"]
        assert len(profile["sections"]) == 6
        assert len(client.get("/api/radar/tracks").json()["tracks"]) == 8


OLD_FEED_TABLE = """
CREATE TABLE feed (
    id INTEGER NOT NULL, feed_url VARCHAR NOT NULL, name VARCHAR NOT NULL,
    name_overridden BOOLEAN NOT NULL, kind VARCHAR NOT NULL, enabled BOOLEAN NOT NULL,
    last_fetch_status VARCHAR, last_fetch_at DATETIME, last_error VARCHAR,
    added_via VARCHAR NOT NULL, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
    PRIMARY KEY (id)
)
"""


def test_a_database_file_in_the_shape_of_release_0_43_0_opens_and_upgrades(tmp_path) -> None:
    """The feed table of that release has no search-text column; the start-up path adds it."""
    import sqlite3

    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(settings.db_path) as raw:
        raw.execute(OLD_FEED_TABLE)
        raw.execute(
            "INSERT INTO feed (feed_url, name, name_overridden, kind, enabled, added_via, "
            "created_at, updated_at) VALUES ('https://old.example/feed', 'Old', 0, 'rss', 1, "
            "'manual', '2026-11-01 00:00:00', '2026-11-01 00:00:00')")
    raw.close()
    with TestClient(create_app(settings, skip_startup_embed=True, radar=True)) as client:
        feeds = {f["kind"]: f for f in client.get("/api/feeds").json()}
        assert {"rss", "hacker_news", "community_papers"} == set(feeds)
        assert feeds["rss"]["name"] == "Old" and feeds["hacker_news"]["enabled"]
        assert len(client.get("/api/radar/profile").json()["profile"]["sections"]) == 6
    engine = create_db_engine(settings.db_path)
    try:
        assert feeds_by_kind(engine)["hacker_news"].search_text == OLD_HN_SEARCH
    finally:
        engine.dispose()
