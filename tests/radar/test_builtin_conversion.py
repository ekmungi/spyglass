"""An edited built-in becomes an ordinary feed or page source: its reader stops, its old stories stay
but stop counting under the row, a story it already stored is not stored again, and it can be added
back from Add source."""

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from spyglass_service.app import create_app
from spyglass_service.collectors.base import CollectedItem
from spyglass_service.collectors.rss import RssCollector
from spyglass_service.config import Settings
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.feed_discovery import FetchOutcome
from spyglass_service.feed_registry import NotAFeedError
from spyglass_service.models import Feed, Item, RunLog
from spyglass_service.radar import page_sources
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.converted_sources import builtin_story_total, drop_builtin_repeats
from spyglass_service.radar.following import source_view
from spyglass_service.radar.page_state import load_state
from spyglass_service.radar.source_address import AddressRefused, change_address
from spyglass_service.radar.sources import collect_all
from spyglass_service.radar.sources.legacy import RecentRssCollector
from spyglass_service.radar.sources.pages import collect_one

FEED = "https://papers.test/daily.xml"


@pytest.fixture
def engine(tmp_path: Path):
    """A fresh database."""
    engine = create_db_engine(tmp_path / "t.db")
    init_db(engine)
    return engine


def _papers(engine, **fields) -> int:
    """The community papers entry, general (its areas are null) and with a kind."""
    values = {"name": "Community papers (Hugging Face)", "kind": "community_papers", "added_via": "manual",
              "name_overridden": True, "source_kind": "research", **fields}
    with Session(engine) as session:
        feed = Feed(feed_url="spyglass-builtin:community_papers", **values)
        session.add(feed)
        session.commit()
        return feed.id


def _paper_items(engine, count: int) -> None:
    """Papers the built-in's reader stored."""
    with Session(engine) as session:
        for n in range(count):
            session.add(Item(source="hf_papers", external_id=f"2611.0000{n}", title=f"Paper {n}",
                             url=f"https://arxiv.org/abs/2611.0000{n}"))
        session.commit()


def _convert(engine, feed_id: int, address: str, tmp_path: Path) -> Feed:
    """Give the built-in a new address."""
    with Session(engine) as session:
        return change_address(session, feed_id, address, reader_path=tmp_path / "reader.db")


def _reads_as_feed(url):
    """Every address reads as a feed."""
    return url, {"title": "Daily papers", "items": 20, "newest": "2026-11-29T10:00:00+00:00"}


def test_convert_community_papers_to_feed(engine, tmp_path) -> None:
    feed_id = _papers(engine)
    with patch.object(feed_actions, "_resolve_and_read", _reads_as_feed):
        _convert(engine, feed_id, FEED, tmp_path)
    with Session(engine) as session:
        row = session.get(Feed, feed_id)
        view = source_view(session, feed_id)
    assert (row.kind, row.converted_from, row.feed_url, row.search_text) == ("rss", "community_papers", FEED, "")
    assert view["builtin"] is None and view["name"] == "Community papers (Hugging Face)"
    assert view["general"] is True and view["kind"] == "research" and view["state"] == "working"


def test_convert_hacker_news_to_a_page_source_empties_its_search(engine, tmp_path, monkeypatch) -> None:
    with Session(engine) as session:
        hn = Feed(feed_url="spyglass-builtin:hacker_news", name="Hacker News", kind="hacker_news",
                  added_via="manual", search_text="imaging", areas='["health"]')
        session.add(hn)
        session.commit()
        feed_id = hn.id
    listing = "".join(f'<a href="https://news.test/item/{n}">A readable story title {n}</a>' for n in range(6))
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=listing, final_url=url, reason_code=None))

    def not_a_feed(url):
        """The address is a page."""
        raise NotAFeedError(url, "not_a_feed")

    with patch.object(feed_actions, "_resolve_and_read", not_a_feed):
        _convert(engine, feed_id, "https://news.test/", tmp_path)
    with Session(engine) as session:
        row = session.get(Feed, feed_id)
        assert load_state(session, feed_id).depth == 2  # "item/<n>" under the page: the pattern learned from it
    assert (row.kind, row.converted_from, row.search_text, row.areas) == ("page", "hacker_news", "", '["health"]')


def test_builtin_reader_stops_after_conversion(engine, tmp_path) -> None:
    feed_id = _papers(engine)
    with patch.object(feed_actions, "_resolve_and_read", _reads_as_feed):
        _convert(engine, feed_id, FEED, tmp_path)
    stub = {key: (lambda engine, settings: (0, "stub")) for key in ("news", "hn", "pages", "gmail", "slack", "watch")}
    collect_all(engine, Settings(_env_file=None, data_dir=tmp_path / "data"), runners=stub)
    with Session(engine) as session:
        run = session.exec(select(RunLog).where(RunLog.source == "radar:hf_papers")).one()
    assert run.status == "skipped"


def test_old_stories_stay_but_stop_counting(engine, tmp_path) -> None:
    feed_id = _papers(engine)
    _paper_items(engine, 3)
    with Session(engine) as session:
        assert source_view(session, feed_id)["stories_30d"] == 3
        assert builtin_story_total(session, session.get(Feed, feed_id)) == 3
    with patch.object(feed_actions, "_resolve_and_read", _reads_as_feed):
        _convert(engine, feed_id, FEED, tmp_path)
    with Session(engine) as session:
        assert len(session.exec(select(Item)).all()) == 3
        assert source_view(session, feed_id)["stories_30d"] == 0


def test_repeat_story_not_stored(engine, tmp_path, monkeypatch) -> None:
    feed_id = _papers(engine)
    _paper_items(engine, 1)
    with patch.object(feed_actions, "_resolve_and_read", _reads_as_feed):
        _convert(engine, feed_id, FEED, tmp_path)
    repeat = CollectedItem(source="rss", external_id="e1", title="Paper 0", url="https://arxiv.org/abs/2611.00000",
                           feed_url=FEED)
    fresh = CollectedItem(source="rss", external_id="e2", title="New", url="https://arxiv.org/abs/2611.99999",
                          feed_url=FEED)
    other = CollectedItem(source="rss", external_id="e3", title="Other feed", url="https://arxiv.org/abs/2611.00000",
                          feed_url="https://elsewhere.test/feed")
    with Session(engine) as session:
        feeds = {f.feed_url: f for f in session.exec(select(Feed)).all()}
        kept = drop_builtin_repeats(session, [repeat, fresh, other], feeds)
    assert [i.external_id for i in kept] == ["e2", "e3"]
    # The feed collector applies it.
    monkeypatch.setattr(RssCollector, "collect", lambda self: [repeat, fresh])
    collector = RecentRssCollector(RssCollector([], tmp_path / "reader.db"), {FEED}, 21, engine=engine)
    assert [i.external_id for i in collector.collect()] == ["e2"]


def test_a_converted_page_source_skips_what_its_built_in_stored(engine, tmp_path, monkeypatch) -> None:
    with Session(engine) as session:
        page = Feed(feed_url="https://hn.test/", name="Hacker News", kind="page", added_via="manual",
                    converted_from="hacker_news")
        session.add(page)
        session.add(Item(source="hn", external_id="1", title="Seen", url="https://hn.test/item/0"))
        session.commit()
        session.refresh(page)
        session.expunge(page)
    listing = "".join(f'<a href="https://hn.test/item/{n}">A readable story title {n}</a>' for n in range(6))
    outcome = FetchOutcome(html=listing, final_url="https://hn.test/", reason_code=None)
    collect_one(engine, page, fetch=lambda url: outcome, read_head=lambda url: None, now=datetime.now(UTC))
    with Session(engine) as session:
        urls = [i.url for i in session.exec(select(Item).where(Item.source == "page")).all()]
    assert "https://hn.test/item/0" not in urls


def test_builtin_to_its_own_api_address_is_refused(engine, tmp_path, monkeypatch) -> None:
    feed_id = _papers(engine)
    monkeypatch.setattr(page_sources, "default_fetch",
                        lambda url: FetchOutcome(html=None, final_url=None, reason_code="not_html"))

    def json_answer(url):
        """The service's own address answers JSON, which is not a feed."""
        raise NotAFeedError(url, "not_a_feed")

    with patch.object(feed_actions, "_resolve_and_read", json_answer), pytest.raises(AddressRefused) as refused:
        _convert(engine, feed_id, "https://huggingface.co/api/daily_papers", tmp_path)
    assert refused.value.code == "not_read"
    with Session(engine) as session:
        assert session.get(Feed, feed_id).kind == "community_papers"


@pytest.fixture
def client(tmp_path: Path):
    """The app on a temporary data folder with the scheduler off."""
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    with TestClient(create_app(settings, skip_startup_embed=True)) as test_client:
        yield test_client


def test_builtin_can_be_added_again(client) -> None:
    engine = client.app.state.engine
    with Session(engine) as session:
        for row in session.exec(select(Feed).where(Feed.kind == "community_papers")).all():
            session.delete(row)
        session.commit()
    feed_id = _papers(engine)
    _paper_items(engine, 2)
    assert client.get(f"/api/radar/following/sources/{feed_id}/stories-total").json() == {"count": 2}
    with patch.object(feed_actions, "_resolve_and_read", _reads_as_feed):
        body = client.put(f"/api/radar/following/sources/{feed_id}/address", json={"address": FEED}).json()
    assert body["builtin"] is None
    added = client.post("/api/feeds/builtin", json={"kind": "community_papers"})
    assert added.status_code in (200, 201)
    with Session(engine) as session:
        kinds = sorted(f.kind for f in session.exec(select(Feed)).all() if f.kind in ("community_papers", "rss"))
    assert kinds == ["community_papers", "rss"]
