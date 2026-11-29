"""Only the Spyglass page itself, and programs that are not web pages, can call the service.

A browser marks every request with where it was started, and a page cannot change that mark. A
page on another port of this computer is "same-site", any other website is "cross-site". Both are
refused when they try to change something, neither is told it may read an answer, and the
addresses whose reading already does work (building a reader document, fetching a picture) refuse
them as well. The page itself, a typed address, the developer's page server and every program
without a browser mark are let through.

The whole application is built here with its real layers, because the rule lives in them.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from spyglass_service import request_guards
from spyglass_service.app import create_app
from spyglass_service.db import init_db
from spyglass_service.radar.profile import get_profile

from .test_assist_support import make_settings

OWN = "http://localhost:7777"
OTHER_PORT = "http://localhost:8080"

# What a browser sends for a page that is not the Spyglass page.
ANOTHER_PAGE = {
    "another local port": {"Origin": OTHER_PORT, "Sec-Fetch-Site": "same-site", "Sec-Fetch-Mode": "cors"},
    "the other name of this computer": {"Origin": "http://127.0.0.1:7777", "Sec-Fetch-Site": "cross-site"},
    "another website": {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
    "an old browser on another local port": {"Origin": OTHER_PORT},
    "an old browser on another website": {"Origin": "https://evil.example"},
    "a mark the service does not know": {"Sec-Fetch-Site": "something-new"},
}
# What the Spyglass page, a typed address, the developer's page server and a program send.
ALLOWED = {
    "the page itself": {"Origin": OWN, "Sec-Fetch-Site": "same-origin"},
    "the page itself in an old browser": {"Origin": OWN},
    "a typed address": {"Sec-Fetch-Site": "none"},
    "the developer's page server": {"Origin": "http://localhost:5173", "Sec-Fetch-Site": "same-origin"},
    "a program": {},
    "the Obsidian app": {"Origin": "app://obsidian.md", "Sec-Fetch-Site": "cross-site"},
}
PROFILE = {"statement": "Planted by another page.", "topics": [], "avoid": ["Planted"]}
# One address of each kind that changes something; a refusal comes before the body is read.
WRITES = [
    ("put", "/api/radar/profile", {"json": PROFILE}),
    ("post", "/api/radar/following/areas", {"json": {"label": "Planted area"}}),
    ("post", "/api/feeds", {"json": {"url": "https://evil.example/feed"}}),
    ("post", "/api/radar/threads", {"json": {"item_ids": []}}),
    ("patch", "/api/settings", {"json": {}}),
    ("post", "/api/refresh", {}),
    ("post", "/api/shutdown", {}),
    ("post", "/mcp/", {"json": {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}}),
]
# Addresses that only read but do work for it, or show what the reader set up.
READS_THAT_WORK = [
    "/api/radar/plugins", "/api/radar/items/1", "/api/radar/items/1/pdf", "/api/radar/filing",
    "/api/radar/privacy/outbound", "/api/radar/feed/items", "/api/radar/agents",
    "/api/radar/img?u=https%3A%2F%2Fevil.example%2Fa.png",
]


@pytest.fixture
def served(tmp_path: Path):
    """The whole application on its real layers, as (app, client, the calls of its stop handler)."""
    stops: list[int] = []
    app = create_app(make_settings(tmp_path), skip_startup_embed=True, radar=True,
                     shutdown_handler=lambda: stops.append(1))
    init_db(app.state.engine)  # the start-up would do this; it is not run here
    yield app, TestClient(app, base_url=OWN), stops
    app.state.engine.dispose()


def statement(app) -> str:
    """The stored text about the reader ("" when there is none)."""
    with Session(app.state.engine) as session:
        return (get_profile(session) or {}).get("statement", "")


@pytest.mark.parametrize("who", ANOTHER_PAGE)
@pytest.mark.parametrize("method,path,kwargs", WRITES)
def test_another_page_cannot_change_anything(served, who, method, path, kwargs):
    app, client, stops = served
    response = getattr(client, method)(path, headers=ANOTHER_PAGE[who], **kwargs)
    assert response.status_code == 403, (who, path, response.text[:200])
    assert statement(app) == "" and stops == []


@pytest.mark.parametrize("who", ALLOWED)
def test_the_page_itself_and_programs_still_change_things(served, who):
    app, client, _stops = served
    response = client.put("/api/radar/profile", headers=ALLOWED[who], json=PROFILE)
    assert response.status_code == 200, (who, response.text[:200])
    assert statement(app) == "Planted by another page."


@pytest.mark.parametrize("who", ["another local port", "another website"])
def test_another_page_is_not_told_it_may_read_an_answer(served, who):
    _app, client, _stops = served
    headers = ANOTHER_PAGE[who]
    read = client.get("/api/radar/profile", headers=headers)
    assert "access-control-allow-origin" not in read.headers
    asked = client.options("/api/radar/profile", headers={
        "Origin": headers["Origin"], "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "content-type"})
    assert "access-control-allow-origin" not in asked.headers


def test_the_obsidian_app_is_still_told_it_may_read(served):
    _app, client, _stops = served
    asked = client.options("/api/health", headers={
        "Origin": "app://obsidian.md", "Access-Control-Request-Method": "GET"})
    assert asked.headers["access-control-allow-origin"] == "app://obsidian.md"


@pytest.mark.parametrize("who", ["another local port", "another website",
                                 "an old browser on another local port"])
@pytest.mark.parametrize("path", READS_THAT_WORK)
def test_another_page_cannot_start_the_reads_that_do_work(served, who, path):
    _app, client, _stops = served
    assert client.get(path, headers=ANOTHER_PAGE[who]).status_code == 403, (who, path)


@pytest.mark.parametrize("who", ["the page itself", "the page itself in an old browser",
                                 "a typed address", "the developer's page server", "a program"])
@pytest.mark.parametrize("path", READS_THAT_WORK)
def test_the_page_itself_and_programs_still_reach_those_reads(served, who, path):
    _app, client, _stops = served
    assert client.get(path, headers=ALLOWED[who]).status_code != 403, (who, path)


# Reading addresses no single check covered; the first three write when they are read (a brief is
# marked as opened, a link to a Claude session is kept alive), the next three do work for it.
ANY_READ = ["/api/radar/today", "/api/radar/briefs/2026-11-01", "/api/link", "/api/radar/engines",
            "/api/radar/setup", "/api/cards/1/jobs", "/api/health", "/api/radar/profile", "/mcp/"]
# What a picture tag or a page load on another page sends: the newer mark and no `Origin`.
PICTURE_TAGS = {
    "a picture tag on another local port": {"Sec-Fetch-Site": "same-site", "Sec-Fetch-Mode": "no-cors",
                                            "Sec-Fetch-Dest": "image"},
    "a picture tag on another website": {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors",
                                         "Sec-Fetch-Dest": "image"},
    "a link on another website": {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"},
}


@pytest.mark.parametrize("who", PICTURE_TAGS)
@pytest.mark.parametrize("path", ANY_READ)
@pytest.mark.parametrize("method", ["get", "head"])
def test_another_page_cannot_call_any_address_of_the_service_even_to_read(served, who, path, method):
    _app, client, _stops = served
    assert getattr(client, method)(path, headers=PICTURE_TAGS[who]).status_code == 403, (who, path)


@pytest.mark.parametrize("who", ["the page itself", "a typed address", "the developer's page server",
                                 "a program", "the Obsidian app"])
@pytest.mark.parametrize("path", ["/api/radar/today", "/api/link", "/api/radar/setup", "/api/health"])
def test_the_page_itself_and_programs_still_read(served, who, path):
    _app, client, _stops = served
    assert client.get(path, headers=ALLOWED[who]).status_code != 403, (who, path)


def test_the_extension_can_still_ask_whether_its_key_is_right(served):
    # The one read that another origin may send: it answers nothing without the install's key.
    _app, client, _stops = served
    asked = client.get("/api/radar/import/direct/check", headers={
        "Origin": "chrome-extension://abcdefghijklmnopabcdefghijklmnop", "Sec-Fetch-Site": "cross-site"})
    assert asked.status_code == 403 and "cross-site" not in asked.text  # refused for the key, by the route


def test_a_page_load_from_another_page_is_not_refused(served):
    # Opening Spyglass by a link on another page or by the import button is a page load, not a call.
    _app, client, _stops = served
    response = client.get("/", headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"})
    assert response.status_code != 403


@pytest.mark.parametrize("site,origins,expected", [
    ("same-origin", [OTHER_PORT], False),   # the browser's newer mark decides when it is there
    ("none", [], False),
    ("same-site", [OWN], True),
    ("cross-site", [], True),
    ("SAME-SITE ", [], True),
    ("", [OWN], False),
    ("", [OWN, OTHER_PORT], True),
    ("", ["http://localhost:7777.evil.example"], True),
    ("", ["null"], True),
    ("", [""], True),
    ("", ["https://localhost:7777"], True),
    ("", [], False),
])
def test_the_one_rule(site, origins, expected):
    assert request_guards.from_another_page(site, origins, "localhost:7777") is expected
