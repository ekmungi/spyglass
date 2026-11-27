"""Tests for the addresses of the Following page, on the whole app with a temporary data folder."""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.models import Feed
from spyglass_service.radar.profile import get_profile

BASE = "/api/radar/following"


def _validator(resolved_url: str, reader_db_path: Path) -> tuple[str, str]:
    """A feed check that accepts any address without the network."""
    return "A Fine Journal", "rss"


@pytest.fixture
def client(tmp_path: Path):
    """The app on a temporary data folder with the scheduler off."""
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    with TestClient(create_app(settings, skip_startup_embed=True)) as test_client:
        yield test_client


def _area(client, label="Health", description="") -> dict:
    """Add an area through the address and return it."""
    response = client.post(f"{BASE}/areas", json={"label": label, "description": description})
    assert response.status_code == 200, response.text
    return response.json()


def _feed_id(client, url="https://example.test/feed.xml", **body) -> int:
    """Add a feed through the add-feed address (the check is stubbed) and return its id."""
    with patch("spyglass_service.feed_registry._validate_feed", _validator):
        response = client.post("/api/feeds", json={"url": url, **body})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def _profile(client) -> dict:
    """The stored profile, read from the app's database."""
    with Session(client.app.state.engine) as session:
        return get_profile(session)


def test_an_empty_folder_answers_an_empty_page(client) -> None:
    body = client.get(BASE).json()
    assert body == {"areas": [], "general": [], "unassigned": [], "sent_by_you": False,
                    "earlier": {"watch_names": 0, "subjects": 0}}


# ---- areas -----------------------------------------------------------------------------------


def test_adding_an_area_answers_the_area_and_it_shows_on_the_page(client) -> None:
    area = _area(client, "Medical devices", "Regulation and clinical evidence.")
    assert area == {"key": "medical-devices", "label": "Medical devices",
                    "description": "Regulation and clinical evidence.", "details": [], "sources": [],
                    "stories_30d": 0}
    assert [a["key"] for a in client.get(BASE).json()["areas"]] == ["medical-devices"]


def test_a_name_in_use_and_an_empty_name_are_refused_with_a_sentence(client) -> None:
    _area(client, "Health")
    clash = client.post(f"{BASE}/areas", json={"label": "health"})
    assert clash.status_code == 422 and clash.json()["detail"] == "There is already an area called health."
    empty = client.post(f"{BASE}/areas", json={"label": "  "})
    assert empty.status_code == 422 and "needs a name" in empty.json()["detail"]
    assert len(client.get(BASE).json()["areas"]) == 1


def test_an_area_can_be_renamed_described_and_moved_with_one_call(client) -> None:
    _area(client, "Health")
    _area(client, "Models")
    response = client.patch(f"{BASE}/areas/models",
                            json={"label": "AI models", "description": "New releases.", "position": 0})
    assert response.status_code == 200
    assert response.json()["label"] == "AI models" and response.json()["description"] == "New releases."
    assert [a["key"] for a in client.get(BASE).json()["areas"]] == ["models", "health"]


def test_changing_an_area_that_does_not_exist_answers_404_and_an_empty_change_422(client) -> None:
    assert client.patch(f"{BASE}/areas/nope", json={"label": "X"}).status_code == 404
    assert client.put(f"{BASE}/areas/nope/details", json={"details": ["a"]}).status_code == 404
    assert client.delete(f"{BASE}/areas/nope").status_code == 404
    _area(client, "Health")
    assert client.patch(f"{BASE}/areas/health", json={}).status_code == 422


def test_details_are_replaced_as_a_whole_list(client) -> None:
    _area(client, "Health")
    response = client.put(f"{BASE}/areas/health/details", json={"details": ["Imaging", "Regulation", "imaging"]})
    assert response.status_code == 200 and response.json()["details"] == ["Imaging", "Regulation"]
    assert client.get(BASE).json()["areas"][0]["details"] == ["Imaging", "Regulation"]
    assert [t["name"] for t in _profile(client)["topics"]] == ["Imaging", "Regulation"]
    assert client.put(f"{BASE}/areas/health/details", json={"details": []}).json()["details"] == []


def test_removing_an_area_answers_what_was_affected(client) -> None:
    _area(client, "Health")
    client.put(f"{BASE}/areas/health/details", json={"details": ["Imaging", "Regulation"]})
    first, second = _feed_id(client, "https://a.test/1"), _feed_id(client, "https://a.test/2")
    client.patch(f"{BASE}/sources/{first}", json={"areas": ["health"]})
    client.patch(f"{BASE}/sources/{second}", json={"general": True})
    response = client.delete(f"{BASE}/areas/health")
    assert response.status_code == 200
    assert response.json() == {"removed": "health", "details_removed": 2, "sources_affected": 1}
    page = client.get(BASE).json()
    assert page["areas"] == [] and [s["id"] for s in page["unassigned"]] == [first]
    assert [s["id"] for s in page["general"]] == [second]


# ---- sources ---------------------------------------------------------------------------------


def test_a_new_feed_is_not_yet_assigned_and_can_be_tied_made_general_and_given_a_kind(client) -> None:
    _area(client, "Health")
    _area(client, "Models")
    feed_id = _feed_id(client)
    assert [s["id"] for s in client.get(BASE).json()["unassigned"]] == [feed_id]

    tied = client.patch(f"{BASE}/sources/{feed_id}", json={"areas": ["health", "models"], "kind": "research"})
    assert tied.status_code == 200
    source = tied.json()
    assert source["areas"] == ["health", "models"] and source["general"] is False
    assert source["kind"] == "research" and source["name"] == "A Fine Journal"
    page = client.get(BASE).json()
    assert [[s["id"] for s in a["sources"]] for a in page["areas"]] == [[feed_id], [feed_id]]

    general = client.patch(f"{BASE}/sources/{feed_id}", json={"general": True}).json()
    assert general["general"] is True and general["areas"] == [] and general["kind"] == "research"
    assert [s["id"] for s in client.get(BASE).json()["general"]] == [feed_id]

    cleared = client.patch(f"{BASE}/sources/{feed_id}", json={"kind": None}).json()
    assert cleared["kind"] is None and cleared["general"] is True


def test_a_wrong_key_a_wrong_kind_or_an_empty_request_changes_nothing(client) -> None:
    _area(client, "Health")
    feed_id = _feed_id(client)
    client.patch(f"{BASE}/sources/{feed_id}", json={"areas": ["health"], "kind": "news"})
    bad_key = client.patch(f"{BASE}/sources/{feed_id}", json={"areas": ["nope"], "kind": "voices"})
    assert bad_key.status_code == 422 and "no area with the key nope" in bad_key.json()["detail"]
    bad_kind = client.patch(f"{BASE}/sources/{feed_id}", json={"areas": [], "kind": "video"})
    assert bad_kind.status_code == 422 and "authorities" in bad_kind.json()["detail"]
    both = client.patch(f"{BASE}/sources/{feed_id}", json={"areas": ["health"], "general": True})
    assert both.status_code == 422
    assert client.patch(f"{BASE}/sources/{feed_id}", json={}).status_code == 422
    assert client.patch(f"{BASE}/sources/{feed_id}", json={"colour": "red"}).status_code == 422
    with Session(client.app.state.engine) as session:
        feed = session.exec(select(Feed)).one()
    assert feed.areas == '["health"]' and feed.source_kind == "news"


def test_changing_a_source_that_does_not_exist_answers_404(client) -> None:
    assert client.patch(f"{BASE}/sources/999", json={"general": True}).status_code == 404


def test_the_add_feed_address_takes_areas_general_and_kind(client) -> None:
    _area(client, "Health")
    with patch("spyglass_service.feed_registry._validate_feed", _validator):
        tied = client.post("/api/feeds", json={"url": "https://a.test/1", "areas": ["health"], "kind": "news"})
        general = client.post("/api/feeds", json={"url": "https://a.test/2", "general": True})
    assert tied.status_code == 200 and tied.json()["areas"] == ["health"]
    assert tied.json()["source_kind"] == "news" and tied.json()["general"] is False
    assert general.json()["general"] is True and general.json()["areas"] == []
    page = client.get(BASE).json()
    assert [s["kind"] for s in page["areas"][0]["sources"]] == ["news"]
    assert len(page["general"]) == 1 and page["unassigned"] == []


def test_the_add_feed_address_refuses_a_wrong_key_or_kind_and_adds_nothing(client) -> None:
    calls = []

    def spy(resolved_url, reader_db_path):
        """Record that the feed was fetched."""
        calls.append(resolved_url)
        return "X", "rss"

    with patch("spyglass_service.feed_registry._validate_feed", spy):
        bad_key = client.post("/api/feeds", json={"url": "https://a.test/1", "areas": ["nope"]})
        bad_kind = client.post("/api/feeds", json={"url": "https://a.test/1", "kind": "video"})
    assert bad_key.status_code == 422 and "no area with the key nope" in bad_key.json()["detail"]
    assert bad_kind.status_code == 422 and "authorities" in bad_kind.json()["detail"]
    assert calls == [] and client.get("/api/feeds").json() == []


def test_the_add_feed_address_without_the_new_fields_works_as_before(client) -> None:
    feed_id = _feed_id(client)
    body = client.get("/api/feeds").json()[0]
    assert body["id"] == feed_id and body["areas"] == [] and body["general"] is False
    assert body["source_kind"] is None and body["kind"] == "rss"


def test_a_built_in_source_is_general_until_the_reader_changes_it(client) -> None:
    _area(client, "Health")
    builtin = client.post("/api/feeds/builtin", json={"kind": "hacker_news"}).json()
    page = client.get(BASE).json()
    assert [s["builtin"] for s in page["general"]] == ["hacker_news"] and page["unassigned"] == []
    client.patch(f"{BASE}/sources/{builtin['id']}", json={"areas": ["health"]})
    page = client.get(BASE).json()
    assert page["general"] == [] and [s["id"] for s in page["areas"][0]["sources"]] == [builtin["id"]]
    client.delete(f"{BASE}/areas/health")
    assert [s["id"] for s in client.get(BASE).json()["unassigned"]] == [builtin["id"]]  # not general
