"""Every fetch an action makes is checked again on each redirect hop and on each address it resolves to.

A public address may send the reader on to this computer (where Spyglass itself listens), to a
private network or to a link-local address. The actions must refuse that with the plain reason and
change nothing. Pages and page searches are tested with a fake transport; feeds, which the feed
library fetches over `requests`, are tested against a small web server on this computer that stands
in for the public site.
"""

import http.server
import threading

import httpx
import pytest
from sqlmodel import Session, select

from spyglass_service.feed_http import REASONS
from spyglass_service.models import Feed
from spyglass_service.radar import netguard
from spyglass_service.radar.actions import feed_actions, reading_actions

from .conftest import run

PUBLIC_PAGE = "https://public.example.org/start"
# Where a public address may send the reader: this computer, a private range, a link-local address
# and a name that means this computer.
INTERNAL_TARGETS = [
    "http://127.0.0.1:7777/api/settings",
    "http://10.1.2.3/admin",
    "http://192.168.0.9/",
    "http://169.254.169.254/latest/meta-data",
    "http://localhost:7777/",
    "http://[::1]:7777/",
]


def _site(redirect_to: str, seen: list[str]):
    """A fake web: the public address redirects to `redirect_to`; every address asked for is recorded."""

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.host == "public.example.org":
            return httpx.Response(302, headers={"Location": redirect_to})
        return httpx.Response(200, headers={"content-type": "text/html"}, text="<html>secret inside</html>")

    return handler


@pytest.mark.parametrize("target", INTERNAL_TARGETS)
def test_reading_a_page_that_redirects_to_an_internal_address_is_refused(source_ctx, monkeypatch, target) -> None:
    seen: list[str] = []
    monkeypatch.setattr("spyglass_service.documents.build_client",
                        lambda: httpx.Client(transport=httpx.MockTransport(_site(target, seen)),
                                             follow_redirects=True))
    monkeypatch.setattr("spyglass_service.fetch_rungs.build_rungs", lambda *a, **k: ())
    result = run(source_ctx, "read_web_page", url=PUBLIC_PAGE)
    assert not result.ok and "private network" in result.error and "secret" not in result.error
    assert seen == [PUBLIC_PAGE]  # the second hop was never sent


def test_a_redirect_chain_longer_than_the_limit_is_refused(source_ctx, monkeypatch) -> None:
    seen: list[str] = []

    def endless(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(302, headers={"Location": f"https://public.example.org/hop{len(seen)}"})

    monkeypatch.setattr("spyglass_service.documents.build_client",
                        lambda: httpx.Client(transport=httpx.MockTransport(endless), follow_redirects=True))
    monkeypatch.setattr("spyglass_service.fetch_rungs.build_rungs", lambda *a, **k: ())
    result = run(source_ctx, "read_web_page", url=PUBLIC_PAGE)
    assert not result.ok and "too many times" in result.error
    assert len(seen) <= netguard.MAX_REDIRECTS + 1


def test_a_name_that_resolves_to_a_private_address_after_the_first_check_is_refused(
        source_ctx, monkeypatch) -> None:
    """The first lookup is public and the next is private (a rebinding name): the hop is checked again."""
    answers = iter([["93.184.216.34"], ["10.0.0.7"]])
    monkeypatch.setattr(netguard, "resolve", lambda host: next(answers, ["10.0.0.7"]))
    netguard.clear_lookup_cache()
    seen: list[str] = []
    monkeypatch.setattr("spyglass_service.documents.build_client",
                        lambda: httpx.Client(transport=httpx.MockTransport(_site("https://other.example.org/", seen)),
                                             follow_redirects=True))
    monkeypatch.setattr("spyglass_service.fetch_rungs.build_rungs", lambda *a, **k: ())
    result = run(source_ctx, "read_web_page", url=PUBLIC_PAGE)
    assert not result.ok and "private network" in result.error
    assert seen == [PUBLIC_PAGE]


@pytest.mark.parametrize("target", INTERNAL_TARGETS)
def test_finding_the_feed_of_a_page_that_redirects_to_an_internal_address_is_refused(
        source_ctx, monkeypatch, target) -> None:
    seen: list[str] = []
    real = netguard.page_client
    monkeypatch.setattr(netguard, "page_client", lambda **kw: netguard.guard_client(
        httpx.Client(transport=httpx.MockTransport(_site(target, seen)), follow_redirects=True)))
    result = run(source_ctx, "sources_find_feed", url=PUBLIC_PAGE)
    monkeypatch.setattr(netguard, "page_client", real)
    assert result.ok and result.result["candidates"] == []
    assert result.result["reason_code"] == "private_address" and "private network" in result.result["reason"]
    assert seen == [PUBLIC_PAGE]


# ---- feeds: the feed library's own session ----------------------------------------------------


class _Web:
    """A small web server on this computer that answers for the "public" host name."""

    def __init__(self) -> None:
        self.hits: list[str] = []
        self.redirect_to = ""
        web = self

        class Handler(http.server.BaseHTTPRequestHandler):
            """Redirect /feed to the chosen target, loop on /loop/N, and record every path asked for."""

            def do_GET(self) -> None:  # noqa: N802 -- the server's fixed name
                web.hits.append(self.path)
                if self.path == "/feed":
                    self._redirect(web.redirect_to)
                elif self.path.startswith("/loop/"):
                    self._redirect(f"http://public.example.org:{web.port}/loop/{int(self.path[6:]) + 1}")
                else:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"<rss/>")

            def _redirect(self, location: str) -> None:
                """Answer with a redirect."""
                self.send_response(302)
                self.send_header("Location", location)
                self.end_headers()

            def log_message(self, *args) -> None:
                """Keep the test output quiet."""

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def web(monkeypatch):
    """A web server for the host name public.example.org: the guard sees a public name, connects to this server."""
    site = _Web()
    real = netguard.checked_addresses
    monkeypatch.setattr(netguard, "checked_addresses",
                        lambda host: ["127.0.0.1"] if host == "public.example.org" else real(host))
    try:
        yield site
    finally:
        site.server.shutdown()
        site.server.server_close()


def _feed_count(ctx) -> int:
    """How many feeds are stored."""
    with Session(ctx.engine) as session:
        return len(session.exec(select(Feed)).all())


@pytest.mark.parametrize("target", [t.replace("7777", "{port}") for t in INTERNAL_TARGETS])
def test_a_feed_that_redirects_to_an_internal_address_is_refused_and_nothing_is_added(
        source_ctx, web, target) -> None:
    web.redirect_to = target.format(port=web.port).replace("/api/settings", "/secret")
    url = f"http://public.example.org:{web.port}/feed"
    tested = run(source_ctx, "sources_test_feed", url=url).result
    assert tested["works"] is False and tested["reason"] == REASONS["private"]
    added = run(source_ctx, "sources_add_feed", url=url)
    assert not added.ok and added.error == REASONS["private"]
    assert _feed_count(source_ctx) == 0
    assert "/feed" in web.hits  # the first hop was made, and it was the only one
    assert all(not h.startswith("/secret") for h in web.hits)


def test_a_feed_with_an_endless_redirect_chain_is_refused_and_nothing_is_added(source_ctx, web) -> None:
    url = f"http://public.example.org:{web.port}/loop/0"
    tested = run(source_ctx, "sources_test_feed", url=url).result
    assert tested["works"] is False and tested["reason"]
    assert not run(source_ctx, "sources_add_feed", url=url).ok
    assert _feed_count(source_ctx) == 0
    assert len(web.hits) < 80  # it gave up; it did not run on


def test_the_feed_actions_build_their_clients_only_through_the_guard() -> None:
    """The one client the search builds is the guarded page client, and the feed reader is guarded by its agent set-up."""
    import inspect

    assert "netguard.page_client(" in inspect.getsource(feed_actions._discover)
    assert "use_browser_user_agent(reader)" in inspect.getsource(feed_actions._read_feed)
    assert "guard_client(" in inspect.getsource(reading_actions._fetch_page)
