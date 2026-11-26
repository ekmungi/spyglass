"""Hacker News and community papers as ordinary entries of the feed list.

Each is a feed row of its own kind; its collector runs only while an enabled row exists.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from spyglass_service.app import create_app
from spyglass_service.collectors.factory import build_collectors
from spyglass_service.collectors.rss import RssCollector
from spyglass_service.config import Settings
from spyglass_service.feed_registry import BUILTIN_SOURCES, add_builtin_source
from spyglass_service.models import Feed
from spyglass_service.radar import sources
from spyglass_service.radar.sources import hackernews, hf_papers
from spyglass_service.radar.sources._common import NotConfigured

from .test_sources_support import make_engine, make_settings


@pytest.fixture
def client(tmp_path: Path):
    """An app on a temporary data folder with the scheduler switched off."""
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    with TestClient(create_app(settings, skip_startup_embed=True)) as test_client:
        yield test_client


def test_the_two_kinds_are_named() -> None:
    assert BUILTIN_SOURCES == {
        "hacker_news": "Hacker News",
        "community_papers": "Community papers (Hugging Face)",
    }


def test_adding_an_entry_answers_with_its_row_and_adding_twice_keeps_one(client) -> None:
    first = client.post("/api/feeds/builtin", json={"kind": "hacker_news"})
    assert first.status_code == 200
    row = first.json()
    assert row["kind"] == "hacker_news" and row["name"] == "Hacker News"
    assert row["enabled"] is True and row["id"] and row["feed_url"]
    again = client.post("/api/feeds/builtin", json={"kind": "hacker_news"}).json()
    assert again["id"] == row["id"]
    listed = [f for f in client.get("/api/feeds").json() if f["kind"] == "hacker_news"]
    assert len(listed) == 1


def test_an_unknown_kind_answers_422_and_changes_nothing(client) -> None:
    assert client.post("/api/feeds/builtin", json={"kind": "fda"}).status_code == 422
    assert client.post("/api/feeds/builtin", json={}).status_code == 422
    assert client.get("/api/feeds").json() == []


def test_the_sources_list_has_the_entries_among_the_feeds_and_no_search_collectors(client) -> None:
    client.post("/api/feeds/builtin", json={"kind": "community_papers"})
    body = client.get("/api/radar/sources").json()
    papers = [f for f in body["feeds"] if f["kind"] == "community_papers"]
    assert [f["name"] for f in papers] == ["Community papers (Hugging Face)"]
    keys = {c["key"] for c in body["collectors"]}
    assert not keys & {"news", "hn", "hf_papers", "watch", "fda"}
    assert {"gmail", "slack", "raindrop"} <= keys
    # Only the rows the From you tab reads; the plain feed collector is one of the feeds.
    assert keys == {"gmail", "slack", "raindrop"}


def test_an_entry_is_switched_off_and_removed_like_a_feed(client) -> None:
    row = client.post("/api/feeds/builtin", json={"kind": "hacker_news"}).json()
    off = client.patch(f"/api/feeds/{row['id']}", json={"enabled": False})
    assert off.status_code == 200 and off.json()["enabled"] is False
    assert client.delete(f"/api/feeds/{row['id']}").status_code == 200
    assert client.get("/api/feeds").json() == []


def _spy(monkeypatch, module, name):
    """Replace a collector with a recorder; returns the list of its calls."""
    calls: list[dict] = []

    def fake(engine, settings, **kwargs):
        calls.append(kwargs)
        return 3

    monkeypatch.setattr(module, name, fake)
    return calls


@pytest.mark.parametrize("runner, kind, module, name", [
    ("_hn", "hacker_news", hackernews, "collect_hackernews"),
    ("_hf", "community_papers", hf_papers, "collect_hf_papers"),
])
def test_a_collector_runs_only_while_an_enabled_entry_exists(
    tmp_path, monkeypatch, runner, kind, module, name
) -> None:
    engine = make_engine(tmp_path)
    try:
        calls = _spy(monkeypatch, module, name)
        run = getattr(sources, runner)
        with pytest.raises(NotConfigured):
            run(engine, make_settings())
        with Session(engine) as session:
            feed = add_builtin_source(session, kind)
            add_builtin_source(session, kind)
            assert run(engine, make_settings()) == (3, "3 new")
            assert len(calls) == 1
            feed.enabled = False
            session.add(feed)
            session.commit()
        with pytest.raises(NotConfigured):
            run(engine, make_settings())
        with Session(engine) as session:
            session.delete(session.exec(select(Feed)).one())
            session.commit()
        with pytest.raises(NotConfigured):
            run(engine, make_settings())
        assert len(calls) == 1
    finally:
        engine.dispose()


def test_collect_all_logs_a_skipped_run_for_an_entry_that_is_absent(tmp_path) -> None:
    engine = make_engine(tmp_path)
    try:
        from spyglass_service.models import RunLog

        stub = {key: (lambda e, s: (0, "0 new")) for key in ("news", "gmail", "slack", "watch")}
        counts = sources.collect_all(engine, make_settings(), runners=stub)
        assert counts["hn"] == 0 and counts["hf_papers"] == 0
        with Session(engine) as session:
            logs = {r.source: r.status for r in session.exec(select(RunLog)).all()}
        assert logs["radar:hn"] == "skipped" and logs["radar:hf_papers"] == "skipped"
    finally:
        engine.dispose()


def test_the_entry_of_hacker_news_carries_its_search_text_to_the_collector(
    tmp_path, monkeypatch
) -> None:
    engine = make_engine(tmp_path)
    try:
        calls = _spy(monkeypatch, hackernews, "collect_hackernews")
        with Session(engine) as session:
            add_builtin_source(session, "hacker_news", search_text="agents OR evals")
        sources._hn(engine, make_settings())
        assert calls == [{"search": "agents OR evals"}]
    finally:
        engine.dispose()


def test_an_entry_the_user_adds_reads_the_front_page_only() -> None:
    seen: list[dict] = []

    def fetch(url: str, params: dict) -> bytes:
        seen.append(params)
        return b'{"hits": []}'

    hackernews.fetch_stories(2, fetch=fetch, now=1_000_000.0)
    assert len(seen) == 1 and "query" not in seen[0]
    seen.clear()
    hackernews.fetch_stories(2, fetch=fetch, now=1_000_000.0, search="agents OR evals")
    assert len(seen) == 2 and seen[1]["query"] == "agents OR evals"


def test_the_feed_collector_ignores_the_two_entries(tmp_path) -> None:
    engine = make_engine(tmp_path)
    settings = SimpleNamespace(data_dir=tmp_path, raindrop_token=None)
    try:
        with Session(engine) as session:
            for kind in BUILTIN_SOURCES:
                add_builtin_source(session, kind)
        assert build_collectors(settings, engine) == []
        with Session(engine) as session:
            session.add(Feed(feed_url="https://f.example/feed", name="F", kind="rss",
                             added_via="manual"))
            session.commit()
        (rss,) = build_collectors(settings, engine)
        assert isinstance(rss, RssCollector) and rss._feed_urls == ["https://f.example/feed"]
    finally:
        engine.dispose()


def test_the_reader_library_is_never_asked_to_fetch_an_entry(tmp_path, monkeypatch) -> None:
    with Session(make_engine(tmp_path)) as session:
        urls = [add_builtin_source(session, kind).feed_url for kind in BUILTIN_SOURCES]
    added: list[str] = []
    monkeypatch.setattr("spyglass_service.collectors.rss.resolve_feed_url",
                        lambda url: added.append(url) or url)
    assert RssCollector(urls, tmp_path / "reader.db").collect() == []
    assert added == []


def test_the_export_leaves_the_entries_out(client) -> None:
    client.post("/api/feeds/builtin", json={"kind": "hacker_news"})
    assert "spyglass-builtin" not in client.get("/api/feeds/export?format=opml").text


def test_an_entry_counts_the_items_its_collector_stored(client) -> None:
    from spyglass_service.collectors.base import CollectedItem
    from spyglass_service.ingest import store_items

    row = client.post("/api/feeds/builtin", json={"kind": "hacker_news"}).json()
    store_items(client.app.state.engine, [
        CollectedItem("hn", "1", "Story", "https://x.example/1"),
        CollectedItem("hn", "2", "Another", "https://x.example/2"),
    ])
    assert [f["item_count"] for f in client.get("/api/feeds").json() if f["id"] == row["id"]] == [2]
    listed = client.get("/api/radar/sources").json()["feeds"]
    assert [f["item_count"] for f in listed if f["id"] == row["id"]] == [2]


def test_the_labels_name_no_fda_collector() -> None:
    from spyglass_service.radar.collector_labels import COLLECTOR_LABELS

    assert "fda" not in COLLECTOR_LABELS
