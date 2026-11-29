"""The addresses a page source goes through: Find, add, the Following page, Test, export and remove."""

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from spyglass_service import feed_discovery
from spyglass_service.app import create_app
from spyglass_service.cards import materialize_cards
from spyglass_service.collectors.base import CollectedItem
from spyglass_service.config import Settings
from spyglass_service.ingest import store_items
from spyglass_service.models import Feed, Item
from spyglass_service.radar import netguard, page_sources
from spyglass_service.radar.actions import feed_actions
from spyglass_service.radar.page_sources import NOT_A_LIST
from spyglass_service.radar.page_state import load_state

from .page_support import PAGE, address, fetch_of, listing

SLUGS = ("first", "second", "third", "fourth", "fifth", "sixth")
BARE = "https://www.example.org/about"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """The app on a temporary data folder, with the web answered by two fixed pages."""
    pages = {PAGE: listing(*SLUGS), BARE: listing()}

    def handler(request: httpx.Request) -> httpx.Response:
        body = pages.get(str(request.url))
        if body is None:
            return httpx.Response(404, headers={"content-type": "text/html"}, text="not here")
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=body)

    monkeypatch.setattr(netguard, "page_client", lambda **kw: netguard.guard_client(httpx.Client(
        transport=httpx.MockTransport(handler), follow_redirects=kw.get("follow_redirects", True))))
    feed_discovery._CACHE.clear()
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    with TestClient(create_app(settings, skip_startup_embed=True)) as test_client:
        yield test_client
    feed_discovery._CACHE.clear()


def _find(client, url: str) -> dict:
    """What Find answers for an address."""
    answer = client.post("/api/feeds/discover", json={"url": url, "depth": 0})
    assert answer.status_code == 200
    return answer.json()


def _add(client, url: str = PAGE, **more) -> dict:
    """Follow a page; returns the stored row as the address answers it."""
    answer = client.post("/api/feeds", json={"url": url, "page": True, **more})
    assert answer.status_code == 200, answer.text
    return answer.json()


def _source(client, feed_id: int) -> dict:
    """The source as the Following page shows it."""
    view = client.get("/api/radar/following").json()
    rows = [*view["general"], *view["unassigned"], *(s for a in view["areas"] for s in a["sources"])]
    return next(row for row in rows if row["id"] == feed_id)


def test_find_offers_a_page_that_has_no_feed_but_lists_articles(client):
    found = _find(client, PAGE)
    assert found["candidates"] == []
    assert found["reason"] is None and found["reason_code"] is None
    assert found["page"] == {
        "address": PAGE, "name": "Example Research", "count": len(SLUGS),
        "titles": [f"Link to {slug}" for slug in SLUGS[:5]], "already_followed": False,
        "suggested_kind": found["page"]["suggested_kind"]}


def test_find_says_plainly_when_a_page_has_neither_a_feed_nor_a_list(client):
    found = _find(client, BARE)
    assert found["candidates"] == [] and found["page"] is None
    assert (found["reason"], found["reason_code"]) == (NOT_A_LIST, "no_feeds")


def test_the_assistants_find_still_reports_no_feed_for_such_a_page(client):
    found = feed_actions._discover(PAGE, False, set())
    assert found.candidates == [] and found.reason == "No feeds found on this page."


def test_adding_a_page_stores_it_and_the_following_page_shows_it_as_a_page(client):
    row = _add(client, name="Example lab", general=True, kind="research")
    assert (row["kind"], row["feed_url"], row["name"]) == ("page", PAGE, "Example lab")
    assert row["general"] is True and row["source_kind"] == "research"
    shown = _source(client, row["id"])
    assert shown["page"] is True and shown["address"] == PAGE and shown["state"] == "working"
    with Session(client.app.state.engine) as session:
        assert load_state(session, row["id"]).depth == 1
    assert _find(client, PAGE)["page"]["already_followed"] is True


def test_a_feed_is_not_shown_as_a_page(client):
    with Session(client.app.state.engine) as session:
        feed = Feed(feed_url="https://journal.example.test/feed.xml", name="A feed", kind="rss", added_via="manual")
        session.add(feed)
        session.commit()
        feed_id = feed.id
    assert _source(client, feed_id)["page"] is False


def test_a_page_that_lists_no_articles_is_refused_with_a_sentence(client):
    answer = client.post("/api/feeds", json={"url": BARE, "page": True})
    assert answer.status_code == 422
    assert answer.json()["detail"] == {"kind": "not_a_page", "url": BARE, "reason": NOT_A_LIST}
    assert client.get("/api/feeds").json() == []


def test_a_page_on_a_private_address_is_refused(client):
    answer = client.post("/api/feeds", json={"url": "http://192.168.1.20/news", "page": True})
    assert answer.status_code == 422
    detail = answer.json()["detail"]
    assert detail["kind"] == "blocked" and "private network" in detail["reason"]
    assert client.get("/api/feeds").json() == []


def test_a_wrong_area_is_refused_before_the_page_is_asked_for(client, monkeypatch):
    def no_download(url: str):
        raise AssertionError("the page was downloaded")

    monkeypatch.setattr(page_sources, "default_fetch", no_download)
    answer = client.post("/api/feeds", json={"url": PAGE, "page": True, "areas": ["no-such-area"]})
    assert answer.status_code == 422


def test_without_the_page_mark_the_address_is_still_read_as_a_feed(client, monkeypatch):
    asked: list[str] = []

    def not_a_feed(session, url, **kwargs):
        asked.append(url)
        raise feed_actions.NotAFeedError(url)

    monkeypatch.setattr("spyglass_service.api_feeds.add_feed", not_a_feed)
    assert client.post("/api/feeds", json={"url": PAGE}).status_code == 422
    assert asked == [PAGE]


def test_test_reads_the_page_once_and_counts_its_articles(client):
    row = _add(client)
    answer = client.post(f"/api/radar/following/sources/{row['id']}/test").json()
    assert (answer["works"], answer["items"], answer["reason"]) == (True, len(SLUGS), None)


def test_test_says_when_the_page_stopped_listing_articles(client, monkeypatch):
    row = _add(client)
    monkeypatch.setattr(page_sources, "default_fetch", fetch_of({PAGE: listing()}))
    answer = client.post(f"/api/radar/following/sources/{row['id']}/test").json()
    assert answer["works"] is False and "no longer lists articles" in answer["reason"]


def test_a_failing_page_says_why_on_the_following_page(client):
    row = _add(client)
    with Session(client.app.state.engine) as session:
        feed = session.get(Feed, row["id"])
        feed.last_fetch_status, feed.last_error = "error", "page:no_list"
        session.add(feed)
        session.commit()
    shown = _source(client, row["id"])
    assert shown["state"] == "failing"
    assert shown["state_detail"] == "The page no longer lists articles the way it did when the source was added."
    with Session(client.app.state.engine) as session:
        feed = session.get(Feed, row["id"])
        feed.last_error = "page:blocked"
        session.add(feed)
        session.commit()
    assert _source(client, row["id"])["state_detail"] == "The page could not be read: the site refused access."


def test_the_export_leaves_page_sources_out(client):
    _add(client)
    with Session(client.app.state.engine) as session:
        session.add(Feed(feed_url="https://journal.example.test/feed.xml", name="A feed", kind="rss",
                         added_via="manual"))
        session.commit()
    for kind in ("opml", "markdown"):
        text = client.get(f"/api/feeds/export?format={kind}").text
        assert "journal.example.test" in text and PAGE not in text


def test_removing_a_page_removes_its_stories_and_what_it_remembered(client):
    row = _add(client)
    engine = client.app.state.engine
    store_items(engine, [CollectedItem(source="page", external_id=address("first"), title="First",
                                       url=address("first"), feed_url=PAGE)])
    materialize_cards(engine)  # removal finds a source's stories through their cards
    assert client.delete(f"/api/feeds/{row['id']}").json()["deleted"] is True
    with Session(engine) as session:
        assert load_state(session, row["id"]) is None
        assert session.exec(select(Item).where(Item.source == "page")).all() == []
        assert session.exec(select(Feed)).all() == []


def test_find_knows_at_once_that_a_page_was_just_added(client):
    assert _find(client, PAGE)["page"]["already_followed"] is False
    _add(client)
    # Find remembers its answers for a minute; adding a source must not leave a stale one.
    assert _find(client, PAGE)["page"]["already_followed"] is True
