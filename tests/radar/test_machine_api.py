"""The Settings routes that ask something of the computer: the browsers, and choosing a file or folder.

They run the whole app with a fake platform, so no test opens a browser or a window.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.machine.platform_base import Browser

BASE = "/api/radar/machine"
FOREIGN = {"Origin": "https://news.example.com", "Sec-Fetch-Site": "cross-site"}


class FakePlatform:
    """An in-memory Platform that records what the routes ask of it."""

    def __init__(self) -> None:
        self.opened: list[str] = []
        self.browsers = [
            Browser("chrome", "Google Chrome", Path("chrome.exe"), "chrome://extensions"),
            Browser("edge", "Microsoft Edge", Path("msedge.exe"), "edge://extensions"),
        ]

    def installed_browsers(self) -> list[Browser]:
        return list(self.browsers)

    def open_extensions_page(self, browser_id: str) -> None:
        if browser_id not in {b.id for b in self.browsers}:
            raise KeyError(browser_id)
        self.opened.append(browser_id)


@pytest.fixture()
def machine(tmp_path: Path):
    """A test client on the whole app, and its fake platform."""
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    platform = FakePlatform()
    app = create_app(settings, platform=platform)
    yield TestClient(app), platform
    app.state.engine.dispose()


def test_without_a_platform_there_are_no_browsers(tmp_path: Path) -> None:
    app = create_app(Settings(_env_file=None, data_dir=tmp_path / "data"))
    try:
        client = TestClient(app)
        assert client.get(f"{BASE}/browsers").json() == []
        assert client.post(f"{BASE}/open-extensions", json={"browser": "chrome"}).status_code == 404
    finally:
        app.state.engine.dispose()


def test_browsers_and_open_extensions_page(machine) -> None:
    client, platform = machine
    assert client.get(f"{BASE}/browsers").json() == [
        {"id": "chrome", "name": "Google Chrome"},
        {"id": "edge", "name": "Microsoft Edge"},
    ]

    opened = client.post(f"{BASE}/open-extensions", json={"browser": "edge"})
    assert opened.status_code == 204
    assert platform.opened == ["edge"]

    unknown = client.post(f"{BASE}/open-extensions", json={"browser": "netscape"})
    assert unknown.status_code == 404
    assert platform.opened == ["edge"]


def test_the_routes_refuse_cross_site_requests(machine) -> None:
    client, platform = machine
    assert client.get(f"{BASE}/browsers", headers=FOREIGN).status_code == 403
    assert client.post(f"{BASE}/open-extensions", json={"browser": "chrome"},
                       headers=FOREIGN).status_code == 403
    assert platform.opened == []


def test_extension_folder_route_returns_the_copy(machine) -> None:
    client, _ = machine
    data = Path(client.app.state.settings.data_dir)
    response = client.get(f"{BASE}/extension")
    assert response.status_code == 200
    assert Path(response.json()["folder"]) == data / "browser-extension"


def test_extension_folder_route_refuses_cross_site_requests(machine) -> None:
    client, _ = machine
    assert client.get(f"{BASE}/extension", headers=FOREIGN).status_code == 403


def test_pick_program_opens_the_file_window_and_hands_back_the_path(machine, monkeypatch) -> None:
    from spyglass_service.machine import file_window
    from spyglass_service.radar.api import machine as machine_api

    client, _ = machine
    asked: list = []

    def pick(title, names):
        asked.append((title, names))
        return "C:\\Tools\\agy.exe"

    monkeypatch.setattr(machine_api, "pick_file", pick)
    reply = client.post(f"{BASE}/pick-program", json={"engine": "antigravity"})
    assert reply.status_code == 200 and reply.json() == {"path": "C:\\Tools\\agy.exe"}
    assert "Antigravity" in asked[0][0] and "agy.exe" in asked[0][1]
    monkeypatch.setattr(machine_api, "pick_file", lambda title, names: None)
    assert client.post(f"{BASE}/pick-program", json={"engine": "claude_code"}).json() == {"path": None}
    # Only the three programs take a path; a key engine and an unknown one do not.
    for engine in ("openrouter", "nope"):
        assert client.post(f"{BASE}/pick-program", json={"engine": engine}).status_code == 404

    def none(title, names):
        raise file_window.NoFileWindow("Browse works on Windows only. Type the path in the box.")

    monkeypatch.setattr(machine_api, "pick_file", none)
    missing = client.post(f"{BASE}/pick-program", json={"engine": "antigravity"})
    assert missing.status_code == 501 and "Type the path" in missing.json()["detail"]

    def busy(title, names):
        raise file_window.WindowAlreadyOpen("The window to choose a file is already open.")

    monkeypatch.setattr(machine_api, "pick_file", busy)
    assert client.post(f"{BASE}/pick-program", json={"engine": "antigravity"}).status_code == 409
    cross = client.post(f"{BASE}/pick-program", json={"engine": "antigravity"},
                        headers=FOREIGN)
    assert cross.status_code == 403


def test_pick_folder_opens_the_folder_window_and_hands_back_the_path(machine, monkeypatch) -> None:
    from spyglass_service.machine import file_window
    from spyglass_service.radar.api import machine as machine_api

    client, _ = machine
    asked: list = []

    def pick(title):
        asked.append(title)
        return "C:/Notes/Projects"

    monkeypatch.setattr(machine_api, "pick_folder", pick)
    reply = client.post(f"{BASE}/pick-folder", json={"purpose": "projects"})
    assert reply.status_code == 200 and reply.json() == {"path": "C:/Notes/Projects"}
    assert asked == ["Choose the folder that holds your projects"]
    monkeypatch.setattr(machine_api, "pick_folder", lambda title: None)
    assert client.post(f"{BASE}/pick-folder", json={"purpose": "notes"}).json() == {"path": None}
    assert client.post(f"{BASE}/pick-folder", json={"purpose": "anything"}).status_code == 422

    def none(title):
        raise file_window.NoFileWindow("Browse works on Windows only. Type the path in the box.")

    monkeypatch.setattr(machine_api, "pick_folder", none)
    missing = client.post(f"{BASE}/pick-folder", json={"purpose": "claude"})
    assert missing.status_code == 501 and "Type the path" in missing.json()["detail"]

    def busy(title):
        raise file_window.WindowAlreadyOpen("The window to choose a folder is already open.")

    monkeypatch.setattr(machine_api, "pick_folder", busy)
    assert client.post(f"{BASE}/pick-folder", json={"purpose": "notes"}).status_code == 409
    assert client.post(f"{BASE}/pick-folder", json={"purpose": "notes"}, headers=FOREIGN).status_code == 403
