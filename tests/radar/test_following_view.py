# ruff: noqa: F811
"""Tests for the read model of the Following page: areas, general, not yet assigned, states, counts."""

from datetime import UTC, datetime, timedelta

from sqlmodel import Session

from spyglass_service.models import Feed, RunLog
from spyglass_service.radar.following import following_view, source_view
from spyglass_service.radar.models import Assessment, RadarDoc, WatchEntity, dumps

from .profile_support import store_sample_profile, with_secrets
from .test_assess_support import add_item
from .test_assist_support import db, empty_db, make_settings  # noqa: F401


def _now() -> datetime:
    """Now as naive UTC, the way SQLite hands datetimes back."""
    return datetime.now(UTC).replace(tzinfo=None)


def _feed(engine, url: str, *, areas=None, kind="rss", **fields) -> int:
    """Store a feed (created long enough ago to be judged quiet) and return its id."""
    values = {"name": url.rsplit("/", 1)[-1], "added_via": "manual", "created_at": _now() - timedelta(days=90),
              **fields}
    with Session(engine) as session:
        feed = Feed(feed_url=url, kind=kind, areas=areas, **values)
        session.add(feed)
        session.commit()
        return feed.id


def _story(engine, feed_url: str | None, *, days=1.0, tier="notable", section="", source="rss") -> int:
    """An item `days` old from a source, judged into a tier and an area."""
    item_id = add_item(engine, f"A story {days} {tier}", source=source, feed_url=feed_url,
                       age_hours=days * 24 + 1)
    with Session(engine) as session:
        session.add(Assessment(item_id=item_id, tier=tier, section=section, stage="triage",
                               assessed_at=_now() - timedelta(days=days)))
        session.commit()
    return item_id


def _view(engine, tmp_path, **settings) -> dict:
    """The read model for the engine's database."""
    with Session(engine) as session:
        return following_view(session, make_settings(tmp_path, **settings))


def test_an_empty_folder_has_nothing_to_show(empty_db, tmp_path) -> None:
    assert _view(empty_db, tmp_path) == {"areas": [], "general": [], "unassigned": [],
                                         "earlier": {"watch_names": 0, "subjects": 0}, "sent_by_you": False}


def test_areas_come_in_profile_order_with_description_and_details(db, tmp_path) -> None:
    view = _view(db, tmp_path)
    assert [a["key"] for a in view["areas"]] == ["models", "labs", "agents", "health", "industry", "direction"]
    health = view["areas"][3]
    assert health["label"] == "Healthcare AI & medtech" and "regulation" in health["description"]
    assert health["details"] == ["AI in medical imaging", "AI regulation"]
    assert view["areas"][5]["details"] == [] and health["sources"] == [] and health["stories_30d"] == 0


def test_a_source_tied_to_two_areas_is_listed_under_both_and_the_rest_are_sorted(db, tmp_path) -> None:
    both = _feed(db, "https://a.test/both", areas='["health","models"]', name="Both", source_kind="research")
    _feed(db, "https://a.test/general", areas='["*"]', name="General")
    _feed(db, "https://a.test/none", areas=None, name="Nothing yet")
    _feed(db, "https://a.test/empty", areas="[]", name="Emptied")
    _feed(db, "https://a.test/zed", areas='["health"]', name="zed")
    _feed(db, "https://a.test/alpha", areas='["health"]', name="Alpha")
    view = _view(db, tmp_path)
    by_key = {a["key"]: [s["name"] for s in a["sources"]] for a in view["areas"]}
    assert by_key["health"] == ["Alpha", "Both", "zed"] and by_key["models"] == ["Both"]
    assert [s["name"] for s in view["general"]] == ["General"]
    assert [s["name"] for s in view["unassigned"]] == ["Emptied", "Nothing yet"]
    source = next(s for s in view["areas"][3]["sources"] if s["id"] == both)
    assert source["areas"] == ["health", "models"] and source["general"] is False
    assert source["kind"] == "research" and source["address"] == "https://a.test/both"
    assert source["builtin"] is None and source["enabled"] is True


def test_a_built_in_source_with_null_is_general_and_an_emptied_one_is_not(db, tmp_path) -> None:
    _feed(db, "spyglass-builtin:hacker_news", kind="hacker_news", name="Hacker News")
    _feed(db, "spyglass-builtin:community_papers", kind="community_papers", areas="[]", name="Community papers")
    view = _view(db, tmp_path)
    assert [(s["name"], s["builtin"]) for s in view["general"]] == [("Hacker News", "hacker_news")]
    assert [s["name"] for s in view["unassigned"]] == ["Community papers"]
    assert view["general"][0]["general"] is True and view["general"][0]["areas"] == []


def test_a_key_of_an_area_that_no_longer_exists_does_not_hide_the_source(db, tmp_path) -> None:
    _feed(db, "https://a.test/stale", areas='["gone"]', name="Stale")
    _feed(db, "https://a.test/mixed", areas='["gone","labs"]', name="Mixed")
    view = _view(db, tmp_path)
    assert [s["name"] for s in view["unassigned"]] == ["Stale"]
    labs = next(a for a in view["areas"] if a["key"] == "labs")
    assert [s["areas"] for s in labs["sources"]] == [["labs"]]


# ---- state -----------------------------------------------------------------------------------


def _only(engine, tmp_path) -> dict:
    """The one source of the view (it is unassigned)."""
    return _view(engine, tmp_path)["unassigned"][0]


def test_a_switched_off_source_is_off_even_when_it_failed(db, tmp_path) -> None:
    _feed(db, "https://a.test/x", enabled=False, last_fetch_status="error", last_error="boom")
    source = _only(db, tmp_path)
    assert source["state"] == "off" and source["enabled"] is False and source["state_detail"] is None


def test_a_feed_whose_last_fetch_failed_is_failing_with_one_sentence(db, tmp_path) -> None:
    _feed(db, "https://a.test/x", last_fetch_status="error", last_error="HTTP 503 from the server")
    source = _only(db, tmp_path)
    assert source["state"] == "failing"
    assert source["state_detail"] == "The feed could not be read: the site reported an error."


def test_a_failing_feed_without_a_reason_still_gets_a_sentence(db, tmp_path) -> None:
    _feed(db, "https://a.test/x", last_fetch_status="error", last_error=None)
    assert _only(db, tmp_path)["state_detail"] == "The feed could not be read: no reason was given."


def test_a_working_feed_that_brought_nothing_for_14_days_is_quiet(db, tmp_path) -> None:
    _feed(db, "https://a.test/x", last_fetch_status="ok")
    _story(db, "https://a.test/x", days=20)
    source = _only(db, tmp_path)
    assert source["state"] == "quiet"
    assert source["state_detail"] == "Nothing new has come from this source in the last 14 days."


def test_a_feed_with_a_story_in_the_last_14_days_is_working(db, tmp_path) -> None:
    _feed(db, "https://a.test/x", last_fetch_status="ok")
    _story(db, "https://a.test/x", days=13)
    source = _only(db, tmp_path)
    assert source["state"] == "working" and source["state_detail"] is None


def test_a_source_younger_than_14_days_with_no_story_is_working_not_quiet(db, tmp_path) -> None:
    _feed(db, "https://a.test/x", created_at=_now() - timedelta(days=2))
    assert _only(db, tmp_path)["state"] == "working"


def test_a_built_in_source_is_failing_when_its_last_run_failed_and_working_after_a_good_run(db, tmp_path) -> None:
    _feed(db, "spyglass-builtin:hacker_news", kind="hacker_news", areas="[]", name="Hacker News")
    with Session(db) as session:
        session.add(RunLog(source="radar:hn", status="error", detail="ConnectError: no route"))
        session.commit()
    source = _only(db, tmp_path)
    assert source["state"] == "failing"
    assert source["state_detail"] == "The service could not be read: the site did not answer."
    with Session(db) as session:
        session.add(RunLog(source="radar:hn", status="ok", detail="3 new"))
        session.commit()
    _story(db, None, days=1, source="hn")
    assert _only(db, tmp_path)["state"] == "working"


# ---- counts ----------------------------------------------------------------------------------


def test_source_counts_cover_30_days_and_the_brief_tiers_and_newest_is_the_latest_item(db, tmp_path) -> None:
    _feed(db, "https://a.test/x", last_fetch_status="ok")
    _story(db, "https://a.test/x", days=1, tier="top")
    _story(db, "https://a.test/x", days=3, tier="notable")
    _story(db, "https://a.test/x", days=5, tier="skim")
    _story(db, "https://a.test/x", days=6, tier="out")
    _story(db, "https://a.test/x", days=7, tier="unjudged")
    _story(db, "https://a.test/x", days=40, tier="top")  # outside 30 days
    _story(db, "https://a.test/other", days=1, tier="top")  # another source
    source = _only(db, tmp_path)
    assert source["stories_30d"] == 5 and source["in_brief_30d"] == 3
    newest = datetime.fromisoformat(source["newest_at"])
    assert newest.tzinfo is not None and abs(newest.astimezone(UTC) - datetime.now(UTC)) < timedelta(days=1.2)


def test_a_source_with_nothing_has_zero_counts_and_no_newest(db, tmp_path) -> None:
    _feed(db, "https://a.test/x")
    source = _only(db, tmp_path)
    assert (source["stories_30d"], source["in_brief_30d"], source["newest_at"]) == (0, 0, None)


def test_a_built_in_source_counts_the_items_stored_under_its_collector(db, tmp_path) -> None:
    _feed(db, "spyglass-builtin:hacker_news", kind="hacker_news", name="Hacker News")
    _feed(db, "spyglass-builtin:community_papers", kind="community_papers", name="Papers")
    _story(db, None, days=1, tier="top", source="hn")
    _story(db, None, days=2, tier="out", source="hn")
    _story(db, None, days=2, tier="notable", source="hf_papers")
    general = {s["name"]: s for s in _view(db, tmp_path)["general"]}
    assert (general["Hacker News"]["stories_30d"], general["Hacker News"]["in_brief_30d"]) == (2, 1)
    assert (general["Papers"]["stories_30d"], general["Papers"]["in_brief_30d"]) == (1, 1)


def test_an_area_counts_the_kept_stories_judged_into_it_in_30_days(db, tmp_path) -> None:
    _story(db, "https://a.test/x", days=1, section="health", tier="out")
    _story(db, "https://a.test/x", days=2, section="health", tier="top")
    _story(db, "https://a.test/x", days=45, section="health")
    _story(db, "https://a.test/x", days=1, section="models")
    _story(db, "https://a.test/x", days=1, section="")
    counts = {a["key"]: a["stories_30d"] for a in _view(db, tmp_path)["areas"]}
    assert counts["health"] == 1 and counts["models"] == 1 and counts["labs"] == 0


# ---- earlier way and channels ----------------------------------------------------------------


def test_earlier_counts_the_names_and_searches_the_folder_holds(db, tmp_path) -> None:
    with Session(db) as session:
        session.add(WatchEntity(name="Acme Imaging", status="active"))
        session.add(WatchEntity(name="Beta Labs", status="muted"))
        session.add(WatchEntity(name="Gamma", status="suggested"))
        session.add(WatchEntity(name="Delta", status="rejected"))
        tracks = [{"id": 1, "label": "A", "query": "a", "section": "health", "kind": "topic", "active": True},
                  {"id": 2, "label": "B", "query": "b", "section": "health", "kind": "topic", "active": False}]
        session.add(RadarDoc(key="tracks", body=dumps({"next_id": 3, "tracks": tracks})))
        session.commit()
    assert _view(db, tmp_path)["earlier"] == {"watch_names": 2, "subjects": 2}


def test_sent_by_you_is_true_when_a_channel_is_set_up(db, tmp_path) -> None:
    settings = with_secrets(make_settings(tmp_path, slack_capture_channel="C123"), slack_bot_token="xoxb-test")
    with Session(db) as session:
        assert following_view(session, settings)["sent_by_you"] is True


# ---- one source ------------------------------------------------------------------------------


def test_source_view_answers_one_source_the_same_way_or_none(db, tmp_path) -> None:
    feed_id = _feed(db, "https://a.test/x", areas='["models"]', last_fetch_status="ok")
    _story(db, "https://a.test/x", days=1, tier="top")
    with Session(db) as session:
        one = source_view(session, feed_id)
        assert source_view(session, 999) is None
    listed = next(s for a in _view(db, tmp_path)["areas"] for s in a["sources"] if s["id"] == feed_id)
    assert one == listed


def test_nothing_in_the_view_depends_on_the_profile_being_there(empty_db, tmp_path) -> None:
    _feed(empty_db, "https://a.test/x", areas='["health"]')
    view = _view(empty_db, tmp_path)
    assert [s["name"] for s in view["unassigned"]] == ["x"]
    store_sample_profile(empty_db)
    assert [s["name"] for s in _view(empty_db, tmp_path)["areas"][3]["sources"]] == ["x"]
