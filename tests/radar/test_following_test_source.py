# ruff: noqa: F811
"""Tests for testing a stored source once (POST /following/sources/{id}/test) and for the suggested kind
on the candidates of the feed finder."""

import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, func, select

from spyglass_service import api_feeds
from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.feed_discovery import Candidate, DiscoverResult
from spyglass_service.feed_registry import NotAFeedError
from spyglass_service.models import Feed, RunLog
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.sources import hackernews, hf_papers

BASE = "/api/radar/following"
KEYS = {"works", "items", "newest_at", "reason", "reason_code", "suggested_kind", "source"}


@pytest.fixture
def client(tmp_path: Path):
    """The app on a temporary data folder with the scheduler off."""
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    with TestClient(create_app(settings, skip_startup_embed=True)) as test_client:
        yield test_client


def _feed(client, url="https://journal.example.test/feed.xml", **fields) -> int:
    """Store a feed and return its id."""
    values = {"name": "A Feed", "kind": "rss", "added_via": "manual", **fields}
    with Session(client.app.state.engine) as session:
        feed = Feed(feed_url=url, **values)
        session.add(feed)
        session.commit()
        return feed.id


def _row(client, feed_id: int) -> Feed:
    """The stored row."""
    with Session(client.app.state.engine) as session:
        return session.get(Feed, feed_id)


def test_a_working_feed_answers_what_one_read_found(client) -> None:
    feed_id = _feed(client, name="Journal of Medical Imaging")
    before = _row(client, feed_id)
    seen = []

    def read(url):
        """A read that finds twelve items."""
        seen.append(url)
        return url, {"title": "Journal of Medical Imaging", "items": 12, "newest": "2026-06-01T10:00:00+00:00"}

    with patch.object(feed_actions, "_resolve_and_read", read):
        response = client.post(f"{BASE}/sources/{feed_id}/test")
    assert response.status_code == 200
    body = response.json()
    assert {k: body[k] for k in KEYS - {"source"}} == {
        "works": True, "items": 12, "newest_at": "2026-06-01T10:00:00+00:00", "reason": None,
        "reason_code": None, "suggested_kind": "research"}
    assert body["source"]["id"] == feed_id and body["source"]["state"] == "working"
    assert seen == ["https://journal.example.test/feed.xml"]
    after = _row(client, feed_id)
    assert (after.areas, after.source_kind, after.name, after.last_fetch_status, after.updated_at) == \
        (before.areas, before.source_kind, before.name, before.last_fetch_status, before.updated_at)


def test_a_feed_that_does_not_work_answers_one_plain_sentence(client) -> None:
    feed_id = _feed(client)

    def read(url):
        """A read that fails."""
        raise NotAFeedError(url, "unreachable")

    with patch.object(feed_actions, "_resolve_and_read", read):
        body = client.post(f"{BASE}/sources/{feed_id}/test").json()
    assert set(body) == KEYS
    assert body["works"] is False and body["items"] == 0 and body["newest_at"] is None
    assert isinstance(body["reason"], str) and body["reason"].endswith(".")
    assert body["suggested_kind"] is None


def test_an_unexpected_failure_is_a_plain_sentence_too(client) -> None:
    feed_id = _feed(client)

    def read(url):
        """A read that breaks in a way nobody planned."""
        raise RuntimeError("secret-token-123 exploded")

    with patch.object(feed_actions, "_resolve_and_read", read):
        body = client.post(f"{BASE}/sources/{feed_id}/test").json()
    assert body["works"] is False and "secret-token-123" not in body["reason"]


def test_a_private_address_is_refused_without_being_read(client) -> None:
    feed_id = _feed(client, url="http://127.0.0.1:9999/feed.xml")
    calls = []
    with patch.object(feed_actions, "_resolve_and_read", lambda url: calls.append(url)):
        body = client.post(f"{BASE}/sources/{feed_id}/test").json()
    assert body["works"] is False and isinstance(body["reason"], str) and calls == []


def test_an_unknown_source_answers_404_with_a_sentence(client) -> None:
    response = client.post(f"{BASE}/sources/999/test")
    assert response.status_code == 404 and response.json()["detail"] == "That source does not exist."


def test_the_test_address_is_covered_by_the_cross_site_guard(client) -> None:
    feed_id = _feed(client)
    response = client.post(f"{BASE}/sources/{feed_id}/test", headers={"Origin": "https://evil.example"})
    assert response.status_code in (400, 403)


PAPERS = json.dumps([{"paper": {"id": "2611.00001", "title": "One"}},
                     {"paper": {"id": "2611.00002", "title": "Two"}}]).encode()


def test_a_built_in_service_is_read_again_with_its_own_kind(client, monkeypatch) -> None:
    feed_id = _feed(client, url="spyglass-builtin:hacker_news", kind="hacker_news", name="Hacker News")
    calls = []

    def get(url, params=None, *, timeout):
        """The search service answering with two stories."""
        calls.append(url)
        return json.dumps({"hits": [{"objectID": "1", "title": "A story", "points": 150},
                                    {"objectID": "2", "title": "Another", "points": 120}]}).encode()

    monkeypatch.setattr(hackernews, "http_get_bytes", get)
    body = client.post(f"{BASE}/sources/{feed_id}/test").json()
    assert set(body) == KEYS and body["works"] is True and body["items"] == 2
    assert body["reason"] is None and body["suggested_kind"] == "voices" and calls == [hackernews.API_URL]


def test_builtin_test_reads_the_service(client, monkeypatch) -> None:
    feed_id = _feed(client, url="spyglass-builtin:community_papers", kind="community_papers", name="Papers")
    with Session(client.app.state.engine) as session:
        session.add(RunLog(source="radar:hf_papers", status="error", detail="ReadTimeout: slow"))
        session.commit()
    calls = []
    monkeypatch.setattr(hf_papers, "http_get_bytes", lambda url, params=None, *, timeout: calls.append(url) or PAPERS)
    body = client.post(f"{BASE}/sources/{feed_id}/test").json()
    assert calls == [hf_papers.API_URL]
    assert body["works"] is True and body["items"] == 2 and body["source"]["state"] == "working"
    assert body["suggested_kind"] == "research"
    view = client.get(BASE).json()
    assert [s["state"] for s in view["general"] if s["id"] == feed_id] == ["working"]


def test_a_built_in_service_that_does_not_answer_does_not_work_and_says_why(client, monkeypatch) -> None:
    feed_id = _feed(client, url="spyglass-builtin:community_papers", kind="community_papers", name="Papers")

    def get(url, params=None, *, timeout):
        """The service timing out."""
        raise httpx.ReadTimeout("The read operation timed out")

    monkeypatch.setattr(hf_papers, "http_get_bytes", get)
    with Session(client.app.state.engine) as session:
        runs_before = session.exec(select(func.count(RunLog.id))).one()
    body = client.post(f"{BASE}/sources/{feed_id}/test").json()
    assert body["works"] is False and body["reason"] == "The service could not be read: the site did not answer."
    assert body["reason_code"] == "no_answer" and body["source"]["state"] == "failing"
    with Session(client.app.state.engine) as session:
        assert session.exec(select(func.count(RunLog.id))).one() == runs_before  # a test logs no collection


def test_the_feed_finder_adds_a_suggested_kind_to_each_candidate(client) -> None:
    found = DiscoverResult(candidates=[
        Candidate("https://arxiv.org/rss/cs.AI", "cs.AI updates", "rss", False),
        Candidate("https://example.com/feed", "Example", "rss", False)])
    with patch.object(api_feeds, "discover", lambda *a, **k: found):
        body = client.post("/api/feeds/discover", json={"url": "https://arxiv.org"}).json()
    assert [(c["feed_url"], c["suggested_kind"]) for c in body["candidates"]] == [
        ("https://arxiv.org/rss/cs.AI", "research"), ("https://example.com/feed", None)]
    assert {"feed_url", "name", "kind", "already_subscribed"} <= set(body["candidates"][0])
