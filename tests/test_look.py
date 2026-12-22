"""The shared look: this copy is unchanged, and the page can read and change the common choice."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.look import shared_look

LOOK = "/api/radar/look"
FOREIGN = {"Origin": "https://news.example.com", "Sec-Fetch-Site": "cross-site"}


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    """The app on an empty data folder."""
    return TestClient(create_app(Settings(_env_file=None, data_dir=tmp_path / "data")))


def test_the_copy_was_not_changed_by_hand():
    """Colours are changed at their source and copied; a change here would be lost with the next copy."""
    assert shared_look.copy_faults() == []


def test_without_a_choice_the_page_keeps_its_own(client):
    """Nobody chose a look on this computer yet."""
    assert client.get(LOOK).json() == {"mode": None}


@pytest.mark.parametrize("mode", shared_look.MODES)
def test_a_choice_is_saved_and_read_back(client, mode):
    """Each of the four signs survives the way through the file."""
    assert client.put(LOOK, json={"mode": mode}).json() == {"mode": mode}
    assert client.get(LOOK).json() == {"mode": mode}


def test_an_older_app_shows_light_for_the_dark_side_panel(client):
    """The file says light and adds the side, so that an app that knows no side panel still reads it."""
    client.put(LOOK, json={"mode": "split"})
    assert json.loads(shared_look.choice_file().read_text(encoding="utf-8")) == {"mode": "light", "side": "dark"}


def test_an_unknown_choice_is_refused(client):
    """Only the four known words reach the file."""
    assert client.put(LOOK, json={"mode": "purple"}).status_code == 422
    assert not shared_look.choice_file().exists()


def test_another_site_cannot_change_the_look(client):
    """A page of another site gets no say in how the apps on this computer look."""
    assert client.put(LOOK, json={"mode": "dark"}, headers=FOREIGN).status_code == 403
    assert not shared_look.choice_file().exists()


def test_a_file_that_cannot_be_written_is_said(client, monkeypatch):
    """The page then keeps the choice for itself."""
    def refuse(mode: str) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr(shared_look, "save_mode", refuse)
    answer = client.put(LOOK, json={"mode": "dark"})
    assert answer.status_code == 500
    assert "Spyglass keeps it" in answer.json()["detail"]
