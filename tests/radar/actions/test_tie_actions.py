"""What a source is for and who speaks in it, through the actions: the add-feed inputs, the two tie
actions and the overview of the Following page."""

import json
from typing import get_args

import pytest
from sqlmodel import Session, select

from spyglass_service import feed_registry
from spyglass_service.models import Feed
from spyglass_service.radar.actions.feed_actions import KindName
from spyglass_service.radar.actions.registry import get_action
from spyglass_service.radar.source_ties import SOURCE_KINDS

from ..profile_support import store_sample_profile
from .conftest import run

FEED = "https://news.example.org/feed.xml"


@pytest.fixture
def valid_feed(monkeypatch):
    """Make every address validate as a working feed called "Example News"."""
    monkeypatch.setattr(feed_registry, "_validate_feed", lambda url, path: ("Example News", "rss"))


@pytest.fixture
def with_areas(source_ctx):
    """The context with the sample profile (areas such as labs, health and agents) stored."""
    store_sample_profile(source_ctx.engine)
    return source_ctx


def _feed(ctx, name: str = "Example News", url: str = FEED, areas: str | None = None,
          kind: str = "rss") -> int:
    """Store one feed row directly; return its id."""
    with Session(ctx.engine) as session:
        feed = Feed(feed_url=url, name=name, kind=kind, added_via="manual", areas=areas)
        session.add(feed)
        session.commit()
        session.refresh(feed)
        return feed.id


def _row(ctx, feed_id: int) -> Feed:
    """The stored row of one feed."""
    with Session(ctx.engine) as session:
        return session.get(Feed, feed_id)


def test_the_kinds_an_action_takes_are_the_five_kinds_of_the_service() -> None:
    assert get_args(KindName) == SOURCE_KINDS


def test_the_new_actions_belong_to_the_following_page() -> None:
    for name in ("sources_set_areas", "sources_set_kind", "sources_overview"):
        assert get_action(name).page == "sources"
    assert get_action("sources_set_areas").writes and not get_action("sources_overview").writes


def test_a_feed_is_added_with_its_areas_and_its_kind(with_areas, valid_feed) -> None:
    result = run(with_areas, "sources_add_feed", url=FEED, areas=["labs", "health"], kind="research")
    assert result.ok, result.error
    row = _row(with_areas, result.result["id"])
    assert json.loads(row.areas) == ["labs", "health"] and row.source_kind == "research"
    assert result.result["areas"] == ["labs", "health"] and result.result["source_kind"] == "research"


def test_adding_a_feed_that_exists_adds_areas_and_a_missing_kind_and_never_takes_anything_away(
        with_areas, valid_feed) -> None:
    first = run(with_areas, "sources_add_feed", url=FEED, name="Kept name")
    again = run(with_areas, "sources_add_feed", url=FEED, name="Other name", areas=["labs"], kind="news")
    assert again.ok and again.result["added"] is False and again.result["id"] == first.result["id"]
    row = _row(with_areas, first.result["id"])
    assert json.loads(row.areas) == ["labs"] and row.source_kind == "news" and row.name == "Kept name"
    more = run(with_areas, "sources_add_feed", url=FEED, areas=["health"], kind="research", general=False)
    row = _row(with_areas, first.result["id"])
    assert more.ok and json.loads(row.areas) == ["labs", "health"] and row.source_kind == "news"
    assert run(with_areas, "sources_add_feed", url=FEED, kind=None, areas=[]).ok
    row = _row(with_areas, first.result["id"])
    assert json.loads(row.areas) == ["labs", "health"] and row.source_kind == "news"


def test_adding_a_general_feed_again_keeps_it_general(with_areas, valid_feed) -> None:
    first = run(with_areas, "sources_add_feed", url=FEED, general=True)
    run(with_areas, "sources_add_feed", url=FEED, areas=["labs"], general=False)
    assert json.loads(_row(with_areas, first.result["id"]).areas) == ["*"]


def test_adding_an_unassigned_feed_again_as_general_makes_it_general(with_areas, valid_feed) -> None:
    first = run(with_areas, "sources_add_feed", url=FEED)
    run(with_areas, "sources_add_feed", url=FEED, general=True)
    assert json.loads(_row(with_areas, first.result["id"]).areas) == ["*"]


def test_a_feed_is_added_as_general(with_areas, valid_feed) -> None:
    result = run(with_areas, "sources_add_feed", url=FEED, general=True, kind="news")
    assert result.ok and result.result["general"] is True
    assert json.loads(_row(with_areas, result.result["id"]).areas) == ["*"]


@pytest.mark.parametrize("args", [
    {"areas": ["nope"]}, {"kind": "blogs"}, {"areas": ["labs"], "general": True}])
def test_a_wrong_area_or_kind_is_refused_before_anything_is_fetched(with_areas, monkeypatch, args) -> None:
    monkeypatch.setattr(feed_registry, "_validate_feed", lambda *a: pytest.fail("no fetch may happen"))
    result = run(with_areas, "sources_add_feed", url=FEED, **args)
    assert not result.ok and result.error.endswith(".")
    with Session(with_areas.engine) as session:
        assert session.exec(select(Feed)).all() == []


def test_a_source_is_tied_to_areas_made_general_and_unassigned(with_areas) -> None:
    feed_id = _feed(with_areas)
    tied = run(with_areas, "sources_set_areas", id=feed_id, areas=["agents"])
    assert tied.ok and tied.result["areas"] == ["agents"] and tied.result["general"] is False
    assert tied.result["label"] == "Changed what the source is for"
    general = run(with_areas, "sources_set_areas", id=feed_id, general=True)
    assert general.ok and json.loads(_row(with_areas, feed_id).areas) == ["*"]
    cleared = run(with_areas, "sources_set_areas", id=feed_id, areas=[])
    assert cleared.ok and json.loads(_row(with_areas, feed_id).areas) == []


@pytest.mark.parametrize("args", [{}, {"areas": ["nope"]}, {"areas": ["labs"], "general": True}])
def test_a_wrong_tie_changes_nothing(with_areas, args) -> None:
    feed_id = _feed(with_areas, areas='["labs"]')
    result = run(with_areas, "sources_set_areas", id=feed_id, **args)
    assert not result.ok and result.error.endswith(".")
    assert _row(with_areas, feed_id).areas == '["labs"]'


def test_the_kind_of_a_source_is_set_and_cleared(with_areas) -> None:
    feed_id = _feed(with_areas)
    result = run(with_areas, "sources_set_kind", id=feed_id, kind="authorities")
    assert result.ok and _row(with_areas, feed_id).source_kind == "authorities"
    assert result.result["label"] == "Set the kind of the source"
    assert run(with_areas, "sources_set_kind", id=feed_id, kind=None).ok
    assert _row(with_areas, feed_id).source_kind is None
    assert not run(with_areas, "sources_set_kind", id=feed_id, kind="video").ok
    assert not run(with_areas, "sources_set_kind", id=feed_id).ok
    assert not run(with_areas, "sources_set_kind", id=9999, kind="news").ok


def test_the_list_of_feeds_says_what_each_is_for_and_who_speaks(with_areas) -> None:
    _feed(with_areas, areas='["labs"]')
    feed = run(with_areas, "sources_list").result["feeds"][0]
    assert feed["areas"] == ["labs"] and feed["general"] is False and feed["source_kind"] is None


def test_the_overview_holds_the_areas_and_each_sources_name_kind_and_areas_but_no_address(with_areas) -> None:
    first = _feed(with_areas, areas='["labs", "health"]')
    _feed(with_areas, name="Wide News", url="https://wide.example.org/rss", areas='["*"]')
    run(with_areas, "sources_set_kind", id=first, kind="research")
    result = run(with_areas, "sources_overview")
    assert result.ok, result.error
    view = result.result
    labs = next(a for a in view["areas"] if a["key"] == "labs")
    assert labs["label"] == "Labs & research" and labs["details"] == ["Evaluation methods for AI systems"]
    assert labs["description"].startswith("What the major AI research labs publish")
    sources = {s["name"]: s for s in view["sources"]}
    assert sources["Example News"] == {"id": first, "name": "Example News", "host": "news.example.org",
                                       "kind": "research", "areas": ["labs", "health"],
                                       "general": False, "built_in": None, "enabled": True,
                                       "state": "working", "reason": None}
    assert sources["Wide News"]["general"] is True
    assert "/feed.xml" not in json.dumps(view) and "/rss" not in json.dumps(view)
    assert view["counts"]["sources"] == 2 and view["counts"]["general"] == 1
    assert {b["kind"] for b in view["built_in_sources_not_added"]} == {"hacker_news", "community_papers"}


def test_the_overview_of_an_empty_spyglass(source_ctx) -> None:
    view = run(source_ctx, "sources_overview").result
    assert view["areas"] == [] and view["sources"] == []
    assert view["counts"] == {"areas": 0, "sources": 0, "general": 0, "not_yet_assigned": 0,
                              "failing": 0}
