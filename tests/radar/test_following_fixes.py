# ruff: noqa: F811
"""Tests for the first round of fixes of the Following storage: adding a known feed, one lock and one
clean-up for every write of the profile, a stale whole-profile write, plain sentences, limits, counts."""

import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.models import Feed, Item, RunLog
from spyglass_service.radar import areas, tracks
from spyglass_service.radar.actions import profile_actions
from spyglass_service.radar.following import following_view, source_view
from spyglass_service.radar.models import Assessment, RadarDoc
from spyglass_service.radar.profile import get_profile, save_profile

from .profile_support import SAMPLE_PROFILE
from .test_assist_support import db, make_settings  # noqa: F401

BASE = "/api/radar/following"
STALE = "The profile was changed elsewhere. Reload the page and make your change again."
NOW = datetime(2026, 6, 15, 12, 0, 0)  # a fixed "now" (naive UTC) for the edge tests


def _validator(resolved_url: str, reader_db_path: Path) -> tuple[str, str]:
    """A feed check that accepts any address without the network."""
    return "A Fine Journal", "rss"


@pytest.fixture
def client(tmp_path: Path):
    """The app on a temporary data folder with the scheduler off."""
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    with TestClient(create_app(settings, skip_startup_embed=True)) as test_client:
        yield test_client


def _areas(client, *labels: str) -> None:
    """Add areas through the address."""
    for label in labels:
        assert client.post(f"{BASE}/areas", json={"label": label}).status_code == 200


def _add(client, url="https://example.test/feed.xml", **body):
    """Post to the add-feed address with the feed check stubbed."""
    with patch("spyglass_service.feed_registry._validate_feed", _validator):
        return client.post("/api/feeds", json={"url": url, **body})


def _stored(engine, url: str) -> Feed:
    """The stored feed row."""
    with Session(engine) as session:
        return session.exec(select(Feed).where(Feed.feed_url == url)).one()


def _feed(engine, url: str, **fields) -> int:
    """Store a feed created long before NOW and return its id."""
    values = {"name": url.rsplit("/", 1)[-1], "kind": "rss", "added_via": "manual",
              "created_at": NOW - timedelta(days=90), **fields}
    with Session(engine) as session:
        feed = Feed(feed_url=url, **values)
        session.add(feed)
        session.commit()
        return feed.id


def _item(engine, url: str | None, *, collected: datetime, tier="notable", section="", judged=None,
          source="rss") -> int:
    """An item collected at `collected`, judged at `judged` (default: the same time)."""
    with Session(engine) as session:
        n = len(session.exec(select(Item.id)).all())
        item = Item(source=source, external_id=f"e{n}", title=f"Story {n}", url=f"https://x.test/{n}",
                    feed_url=url, fetched_at=collected)
        session.add(item)
        session.commit()
        session.add(Assessment(item_id=item.id, tier=tier, section=section, assessed_at=judged or collected))
        session.commit()
        return item.id


# ---- 1. adding a feed that already exists ----------------------------------------------------


def test_adding_a_known_feed_with_areas_ties_it_and_answers_the_changed_row(client) -> None:
    _areas(client, "Health", "Models")
    assert _add(client).json()["areas"] == []
    again = _add(client, areas=["health", "models"], kind="research")
    assert again.status_code == 200
    body = again.json()
    assert body["areas"] == ["health", "models"] and body["source_kind"] == "research"
    assert _stored(client.app.state.engine, "https://example.test/feed.xml").areas == '["health","models"]'
    page = client.get(BASE).json()
    assert page["unassigned"] == [] and len(page["areas"][0]["sources"]) == 1


def test_adding_a_known_feed_as_general_or_with_only_a_kind(client) -> None:
    _areas(client, "Health")
    _add(client)
    assert _add(client, general=True).json()["general"] is True
    only_kind = _add(client, kind="news").json()
    assert only_kind["source_kind"] == "news" and only_kind["general"] is True  # the tie is kept


def test_adding_a_known_feed_without_the_new_fields_changes_nothing(client) -> None:
    _areas(client, "Health")
    _add(client, areas=["health"], kind="news")
    again = _add(client).json()
    assert again["areas"] == ["health"] and again["source_kind"] == "news"


def test_adding_a_known_feed_with_a_wrong_key_is_refused_and_changes_nothing(client) -> None:
    _areas(client, "Health")
    _add(client, areas=["health"])
    refused = _add(client, areas=["nope"])
    assert refused.status_code == 422 and "no area with the key nope" in refused.json()["detail"]
    assert _stored(client.app.state.engine, "https://example.test/feed.xml").areas == '["health"]'


# ---- 2. one lock and one clean-up for every write of the profile -----------------------------


def _tie(engine, areas_text: str, url="https://a.test/1") -> None:
    """Store a feed with the given stored areas text."""
    _feed(engine, url, areas=areas_text)


def test_saving_a_profile_without_an_area_removes_its_key_from_every_source(db) -> None:
    _tie(db, '["health"]', "https://a.test/1")
    _tie(db, '["health","models"]', "https://a.test/2")
    _tie(db, '["*"]', "https://a.test/3")
    _tie(db, None, "https://a.test/4")
    with Session(db) as session:
        doc = get_profile(session)
        doc["sections"] = [s for s in doc["sections"] if s["key"] != "health"]
        doc["topics"] = [t for t in doc["topics"] if t["section"] != "health"]
        save_profile(session, doc)
    stored = {u[-1]: _stored(db, f"https://a.test/{u[-1]}").areas for u in "1234"}
    assert stored == {"1": "[]", "2": '["models"]', "3": '["*"]', "4": None}


def test_a_later_area_with_the_same_key_does_not_inherit_the_old_sources(db) -> None:
    _tie(db, '["direction"]')
    with Session(db) as session:
        doc = get_profile(session)
        doc["sections"] = [s for s in doc["sections"] if s["key"] != "direction"]
        save_profile(session, doc)
        areas.add_area(session, "Direction")
    with Session(db) as session:
        view = following_view(session, make_settings(Path(".")))
    assert [a["sources"] for a in view["areas"] if a["key"] == "direction"] == [[]]
    assert len(view["unassigned"]) == 1


def test_a_section_removed_by_the_profile_assistants_action_leaves_no_stale_key(db) -> None:
    _tie(db, '["direction"]')
    ctx = SimpleNamespace(session=lambda: Session(db))
    profile_actions._remove_section(ctx, profile_actions.SectionKeyInput(key="direction"))
    assert _stored(db, "https://a.test/1").areas == "[]"


def test_a_section_removed_through_the_profile_address_leaves_no_stale_key(client) -> None:
    _areas(client, "Health", "Models")
    feed_id = _add(client).json()["id"]
    client.patch(f"{BASE}/sources/{feed_id}", json={"areas": ["health", "models"]})
    profile = client.get("/api/radar/profile").json()["profile"]
    profile["sections"] = [s for s in profile["sections"] if s["key"] != "health"]
    assert client.put("/api/radar/profile", json=profile).status_code == 200
    assert _stored(client.app.state.engine, "https://example.test/feed.xml").areas == '["models"]'


def _race(first, second, delay=0.1) -> list:
    """Run `first` and then, `delay` later, `second` in two threads; return the exceptions they raised."""
    errors: list = []

    def run(fn, wait):
        """Run one writer, keeping its exception."""
        try:
            time.sleep(wait)
            fn()
        except Exception as exc:  # noqa: BLE001 -- reported by the test
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(first, 0)), threading.Thread(target=run, args=(second, delay))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    return errors


def _slow_save(monkeypatch, module) -> None:
    """Make `module.save_profile` pause before saving, so a writer without the lock would be overtaken."""
    real = module.save_profile

    def slow(session, doc):
        """Save after a pause."""
        time.sleep(0.4)
        return real(session, doc)

    monkeypatch.setattr(module, "save_profile", slow)


def test_two_area_writers_at_the_same_moment_do_not_lose_each_other(db, monkeypatch) -> None:
    _slow_save(monkeypatch, areas)

    def add(label):
        """Add one area in its own session."""
        def go():
            with Session(db) as session:
                areas.add_area(session, label)
        return go

    assert _race(add("One"), add("Two")) == []
    with Session(db) as session:
        assert {"one", "two"} <= {s["key"] for s in get_profile(session)["sections"]}


def test_a_followed_subject_added_during_an_area_change_is_not_lost(db, monkeypatch) -> None:
    _slow_save(monkeypatch, areas)

    def area():
        """Add an area (slowly)."""
        with Session(db) as session:
            areas.add_area(session, "One")

    def topic():
        """Add a topic the way following a subject does."""
        with Session(db) as session:
            assert tracks._add_topic(session, "Capsule endoscopy", "models")

    assert _race(area, topic) == []
    with Session(db) as session:
        doc = get_profile(session)
    assert "one" in [s["key"] for s in doc["sections"]]
    assert "Capsule endoscopy" in [t["name"] for t in doc["topics"]]


def test_the_profile_address_checks_the_version_under_the_lock(client, monkeypatch) -> None:
    _areas(client, "Health")
    engine = client.app.state.engine
    _slow_save(monkeypatch, areas)
    seen: list[int] = []

    def area():
        """Add an area (slowly)."""
        with Session(engine) as session:
            areas.add_area(session, "Models")

    def put():
        """Replace the whole profile from a copy read before the area was added."""
        doc = client.get("/api/radar/profile").json()["profile"]
        doc["statement"] = "From an older copy."
        seen.append(client.put("/api/radar/profile", json=doc).status_code)

    assert _race(area, put, delay=0.1) == []
    assert seen == [409]  # without the lock the check would pass and the new area would be erased
    with Session(engine) as session:
        assert [s["key"] for s in get_profile(session)["sections"]] == ["health", "models"]


# ---- 3. a stale whole-profile write ----------------------------------------------------------


def test_a_whole_profile_write_with_an_old_version_is_refused_with_409_and_stores_nothing(client) -> None:
    _areas(client, "Health")
    old = client.get("/api/radar/profile").json()["profile"]
    _areas(client, "Models")  # another page changed the profile
    old["statement"] = "From a page opened before."
    response = client.put("/api/radar/profile", json=old)
    assert response.status_code == 409 and response.json()["detail"] == STALE
    stored = client.get("/api/radar/profile").json()["profile"]
    assert [s["key"] for s in stored["sections"]] == ["health", "models"] and stored["statement"] == ""


def test_a_whole_profile_write_with_the_current_version_or_none_goes_through(client) -> None:
    _areas(client, "Health")
    current = client.get("/api/radar/profile").json()["profile"]
    current["statement"] = "Current."
    assert client.put("/api/radar/profile", json=current).status_code == 200
    without_version = {"statement": "No version given.", "sections": current["sections"]}
    assert client.put("/api/radar/profile", json=without_version).status_code == 200
    assert client.get("/api/radar/profile").json()["profile"]["statement"] == "No version given."


# ---- 4. plain sentences ----------------------------------------------------------------------


@pytest.mark.parametrize("raw, why", [
    ("ConnectError: [Errno 11001] getaddrinfo failed", "the site did not answer"),
    ("ReadTimeout: timed out after 30s", "the site did not answer"),
    ("HTTPStatusError: 404 Not Found for url https://x.test/f", "the address was not found"),
    ("HTTP 403 Forbidden", "the site refused access"),
    ("HTTPStatusError: 503 Service Unavailable", "the site reported an error"),
    ("SSLError: certificate verify failed", "the site's security certificate could not be checked"),
    ("ParserError: mismatched tag at line 3", "the page did not hold a readable feed"),
    ("KeyError: 'secret-token-123'", "something went wrong while reading it"),
    (None, "no reason was given"),
])
def test_a_failing_source_gets_a_plain_sentence_and_never_raw_exception_text(db, raw, why) -> None:
    _feed(db, "https://a.test/x", last_fetch_status="error", last_error=raw)
    with Session(db) as session:
        feed_id = session.exec(select(Feed.id)).one()
        source = source_view(session, feed_id, now=NOW)
    assert source["state"] == "failing"
    assert source["state_detail"] == f"The feed could not be read: {why}."


def test_a_failing_built_in_service_gets_a_plain_sentence_with_or_without_a_run(db) -> None:
    _feed(db, "spyglass-builtin:hacker_news", kind="hacker_news", name="Hacker News",
          last_fetch_status="error", last_error="ConnectError: boom")  # no run on record: must not raise
    with Session(db) as session:
        feed_id = session.exec(select(Feed.id)).one()
        assert source_view(session, feed_id, now=NOW)["state"] == "failing"
        session.add(RunLog(source="radar:hn", status="error", detail="ReadTimeout: slow"))
        session.commit()
        source = source_view(session, feed_id, now=NOW)
    assert source["state_detail"] == "The service could not be read: the site did not answer."


def test_a_built_in_row_with_no_run_and_no_error_does_not_raise(db) -> None:
    _feed(db, "spyglass-builtin:hacker_news", kind="hacker_news", name="Hacker News")
    with Session(db) as session:
        assert following_view(session, make_settings(Path(".")), now=NOW)["general"][0]["state"] == "quiet"


@pytest.mark.parametrize("call, body", [
    ("post", ("/areas", {})),
    ("post", ("/areas", {"label": 5})),
    ("post", ("/areas", {"label": "X", "colour": "crimson"})),
    ("post", ("/areas", {"label": "X", "key": "Bad Key!"})),
    ("patch", ("/areas/health", {"position": "first"})),
    ("patch", ("/sources/1", {"areas": "health"})),
    ("put", ("/areas/health/details", {})),
    ("put", ("/areas/health/details", {"details": "one"})),
])
def test_a_body_that_breaks_the_contract_answers_422_with_one_plain_sentence(client, call, body) -> None:
    _areas(client, "Health")
    path, payload = body
    response = getattr(client, call)(BASE + path, json=payload)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, str) and detail.endswith(".") and "\n" not in detail
    assert "Bad Key!" not in detail and "crimson" not in detail  # the input is never echoed


def test_a_body_that_is_not_json_answers_a_plain_sentence(client) -> None:
    response = client.post(f"{BASE}/areas", content=b"{not json", headers={"content-type": "application/json"})
    assert response.status_code == 422 and isinstance(response.json()["detail"], str)


# ---- 5. limits -------------------------------------------------------------------------------


def test_more_than_twenty_areas_in_a_list_are_refused_with_a_sentence(client) -> None:
    feed_id = _add(client).json()["id"]
    keys = [f"k{n}" for n in range(21)]
    patched = client.patch(f"{BASE}/sources/{feed_id}", json={"areas": keys})
    assert patched.status_code == 422 and patched.json()["detail"] == "A source can be tied to at most 20 areas."
    added = _add(client, "https://other.test/f", areas=keys)
    assert added.status_code == 422 and "at most 20 areas" in added.json()["detail"]
    assert client.get("/api/feeds").json()[0]["areas"] == []


def test_an_unknown_key_is_never_echoed_in_full(client) -> None:
    feed_id = _add(client).json()["id"]
    response = client.patch(f"{BASE}/sources/{feed_id}", json={"areas": ["x" * 5000]})
    assert response.status_code == 422 and len(response.json()["detail"]) < 400


def test_the_name_and_the_description_of_an_area_keep_the_profile_limits(client) -> None:
    long_name = client.post(f"{BASE}/areas", json={"label": "n" * 201})
    assert long_name.status_code == 422 and "1 to 200 characters" in long_name.json()["detail"]
    long_text = client.post(f"{BASE}/areas", json={"label": "Fine", "description": "d" * 601})
    assert long_text.status_code == 422 and "at most 600 characters" in long_text.json()["detail"]
    assert client.post(f"{BASE}/areas", json={"label": "n" * 200, "description": "d" * 600}).status_code == 200
    renamed = client.patch(f"{BASE}/areas/{'n' * 28}", json={"label": "n" * 201})
    assert renamed.status_code == 422 and "1 to 200 characters" in renamed.json()["detail"]


def test_a_detail_over_200_characters_is_refused_with_a_sentence(client) -> None:
    _areas(client, "Health")
    response = client.put(f"{BASE}/areas/health/details", json={"details": ["d" * 201]})
    assert response.status_code == 422 and "1 to 200 characters" in response.json()["detail"]


def test_an_area_key_that_is_not_a_key_is_refused_by_the_function_too(db) -> None:
    with Session(db) as session, pytest.raises(areas.FollowingError, match="key must start with a letter"):
        areas.add_area(session, "Fine", key="Bad Key")


# ---- 6. counts at the exact edges ------------------------------------------------------------


def _counts(engine, url: str) -> dict:
    """The one source's counts and state at the fixed NOW."""
    with Session(engine) as session:
        feed_id = session.exec(select(Feed.id).where(Feed.feed_url == url)).one()
        return source_view(session, feed_id, now=NOW)


def test_the_30_day_window_includes_exactly_30_days_and_excludes_one_second_more(db) -> None:
    _feed(db, "https://a.test/x", last_fetch_status="ok")
    _item(db, "https://a.test/x", collected=NOW - timedelta(days=30), tier="top")
    _item(db, "https://a.test/x", collected=NOW - timedelta(days=30, seconds=1), tier="top")
    source = _counts(db, "https://a.test/x")
    assert (source["stories_30d"], source["in_brief_30d"]) == (1, 1)


def test_the_14_day_window_makes_a_source_working_at_exactly_14_days_and_quiet_after(db) -> None:
    _feed(db, "https://a.test/edge", last_fetch_status="ok")
    _item(db, "https://a.test/edge", collected=NOW - timedelta(days=14))
    assert _counts(db, "https://a.test/edge")["state"] == "working"
    _feed(db, "https://a.test/late", last_fetch_status="ok")
    _item(db, "https://a.test/late", collected=NOW - timedelta(days=14, seconds=1))
    assert _counts(db, "https://a.test/late")["state"] == "quiet"


def test_a_source_is_old_enough_to_be_quiet_at_exactly_14_days(db) -> None:
    _feed(db, "https://a.test/old", created_at=NOW - timedelta(days=14))
    _feed(db, "https://a.test/new", created_at=NOW - timedelta(days=14) + timedelta(seconds=1))
    assert _counts(db, "https://a.test/old")["state"] == "quiet"
    assert _counts(db, "https://a.test/new")["state"] == "working"


def test_the_newest_collection_is_reported_to_the_second(db) -> None:
    _feed(db, "https://a.test/x")
    when = NOW - timedelta(days=3, hours=5, seconds=7)
    _item(db, "https://a.test/x", collected=when)
    _item(db, "https://a.test/x", collected=when - timedelta(days=1))
    assert _counts(db, "https://a.test/x")["newest_at"] == when.replace(tzinfo=UTC).isoformat()


def test_an_areas_story_count_keeps_kept_stories_collected_in_30_days(db) -> None:
    _item(db, None, collected=NOW - timedelta(days=1), section="health", tier="top")
    _item(db, None, collected=NOW - timedelta(days=1), section="health", tier="skim")
    _item(db, None, collected=NOW - timedelta(days=1), section="health", tier="out")  # left out: not counted
    _item(db, None, collected=NOW - timedelta(days=30), section="health", tier="notable")  # the edge: counted
    _item(db, None, collected=NOW - timedelta(days=30, seconds=1), section="health")  # one second too old
    # collected long ago but judged again today (a new profile version): not a story of the last 30 days
    _item(db, None, collected=NOW - timedelta(days=60), judged=NOW, section="health")
    # collected today but judged long ago: counts, the collection time decides
    _item(db, None, collected=NOW, judged=NOW - timedelta(days=60), section="health")
    _item(db, None, collected=NOW, section="models")
    with Session(db) as session:
        counts = {a["key"]: a["stories_30d"] for a in following_view(session, make_settings(Path(".")), now=NOW)["areas"]}
    assert counts["health"] == 4 and counts["models"] == 1 and counts["labs"] == 0


def test_the_sample_profile_is_untouched_by_these_helpers(db) -> None:
    with Session(db) as session:
        assert get_profile(session)["sections"] == SAMPLE_PROFILE["sections"]


# ---- round 2 ---------------------------------------------------------------------------------


def _slow_validation(monkeypatch) -> None:
    """Make a subject's section check pause after it read the profile, so a second writer can save in between.

    The check keeps its copy of the stored profile row alive (as any code holding a reference does), so
    the session would hand that same stale copy to a later read unless the whole change runs under the lock.
    """
    real = tracks.validate_section
    held: list = []

    def slow(session, section):
        """Check the section, keep the row it read, then wait."""
        result = real(session, section)
        held.append(session.get(RadarDoc, "profile"))
        time.sleep(0.4)
        return result

    monkeypatch.setattr(tracks, "validate_section", slow)


def test_following_a_subject_does_not_overwrite_an_area_saved_during_its_validation(db, monkeypatch) -> None:
    _slow_validation(monkeypatch)

    def follow():
        """Follow a subject the way the Watch page does (it also adds the topic)."""
        tracks.create_track(db, label="Capsule endoscopy AI", query="capsule endoscopy", section="models",
                            kind="topic")

    def area():
        """Another writer adds an area meanwhile."""
        with Session(db) as session:
            areas.add_area(session, "One")

    assert _race(follow, area) == []
    with Session(db) as session:
        doc = get_profile(session)
    assert "one" in [s["key"] for s in doc["sections"]]
    assert "Capsule endoscopy AI" in [t["name"] for t in doc["topics"]]


def test_changing_a_subjects_section_does_not_overwrite_an_area_saved_during_its_validation(db, monkeypatch) -> None:
    track = tracks.create_track(db, label="Capsule endoscopy AI", query="capsule endoscopy", section="models",
                                kind="topic")
    _slow_validation(monkeypatch)

    def change():
        """Move the subject to another area (this renames its topic)."""
        tracks.update_track(db, track["id"], {"section": "labs"})

    def area():
        """Another writer adds an area meanwhile."""
        with Session(db) as session:
            areas.add_area(session, "One")

    assert _race(change, area) == []
    with Session(db) as session:
        doc = get_profile(session)
    assert "one" in [s["key"] for s in doc["sections"]]
    assert [t["section"] for t in doc["topics"] if t["name"] == "Capsule endoscopy AI"] == ["labs"]


def test_a_key_removed_while_a_new_feed_is_fetched_is_dropped_and_the_stored_row_is_answered(client) -> None:
    _areas(client, "Health", "Models")
    engine = client.app.state.engine
    from spyglass_service import api_feeds
    real = api_feeds.add_feed

    def remove_then_add(session, *args, **kwargs):
        """Another request removes the area Health while this feed is being fetched."""
        with Session(engine) as other:
            areas.remove_area(other, "health")
        return real(session, *args, **kwargs)

    with patch.object(api_feeds, "add_feed", remove_then_add):
        response = _add(client, areas=["health", "models"], kind="news")
    assert response.status_code == 200
    assert response.json()["areas"] == ["models"] and response.json()["source_kind"] == "news"
    assert _stored(engine, "https://example.test/feed.xml").areas == '["models"]'


def test_a_key_removed_while_a_new_feed_is_fetched_leaves_it_not_yet_assigned_not_with_the_old_key(client) -> None:
    _areas(client, "Health")
    engine = client.app.state.engine
    from spyglass_service import api_feeds
    real = api_feeds.add_feed

    def remove_then_add(session, *args, **kwargs):
        """Remove the area during the fetch."""
        with Session(engine) as other:
            areas.remove_area(other, "health")
        return real(session, *args, **kwargs)

    with patch.object(api_feeds, "add_feed", remove_then_add):
        response = _add(client, areas=["health"])
    assert response.status_code == 200 and response.json()["areas"] == []
    _areas(client, "Health")  # a later area with the same key must not inherit the feed
    assert client.get(BASE).json()["areas"][0]["sources"] == []
    assert len(client.get(BASE).json()["unassigned"]) == 1


def test_a_known_feed_given_a_key_removed_meanwhile_is_not_refused_after_the_fact(client) -> None:
    _areas(client, "Health", "Models")
    engine = client.app.state.engine
    _add(client)
    from spyglass_service import api_feeds
    real = api_feeds.add_feed

    def remove_then_add(session, *args, **kwargs):
        """Remove the area during the call."""
        with Session(engine) as other:
            areas.remove_area(other, "health")
        return real(session, *args, **kwargs)

    with patch.object(api_feeds, "add_feed", remove_then_add):
        response = _add(client, areas=["health", "models"])
    assert response.status_code == 200 and response.json()["areas"] == ["models"]


def test_the_plain_sentence_never_repeats_more_than_40_characters_of_what_was_sent(client) -> None:
    response = client.post(f"{BASE}/areas", json={"label": "X", "q" * 300: 1})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "q" * 41 not in detail and "q" * 40 in detail and len(detail) < 150


@pytest.mark.parametrize("key", ["good\n", "good\r\n", "go od", "Good"])
def test_a_key_with_a_trailing_line_break_or_bad_characters_is_refused_with_the_plain_sentence(db, key) -> None:
    with Session(db) as session, pytest.raises(areas.FollowingError, match="key must start with a letter"):
        areas.add_area(session, "Fine", key=key)


def test_a_details_list_over_the_limit_is_refused_before_anything_else_is_done(db) -> None:
    bad = ["x" * 5000] * 101  # the count is checked first, so the long names are never cleaned
    with Session(db) as session, pytest.raises(areas.FollowingError, match="at most 100 details"):
        areas.set_details(session, "health", bad)
