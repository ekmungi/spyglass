"""The title and the publication date an article page states about itself."""

from datetime import UTC, datetime

import httpx

from spyglass_service.radar.capture_title import fetch_head, fetch_title
from spyglass_service.radar.page_header import header_of, page_name


def _page(head: str, body: str = "") -> str:
    """A small page with the given head and body content."""
    return f"<html><head>{head}</head><body>{body}</body></html>"


def test_title_is_the_shared_title_before_the_window_title():
    page = _page('<title>Study | Example</title><meta property="og:title" content="A study of things"/>')
    assert header_of(page).title == "A study of things"


def test_title_falls_back_to_the_window_title_and_then_to_none():
    assert header_of(_page("<title>Study &amp; more</title>")).title == "Study & more"
    assert header_of(_page("")).title is None


def test_the_name_of_a_whole_page_is_its_window_title_before_its_shared_title():
    page = _page('<title>Research | Example Lab</title><meta property="og:title" content="Research"/>')
    assert page_name(page) == "Research | Example Lab"
    assert page_name(_page('<meta property="og:title" content="Research"/>')) == "Research"
    assert page_name(_page("<title>  Spread\n over lines </title>")) == "Spread over lines"
    assert page_name(_page("")) is None


def test_date_is_read_from_the_published_time_of_the_header():
    page = _page('<meta property="article:published_time" content="2026-10-23T00:00:00.000Z"/>')
    assert header_of(page).published == datetime(2026, 10, 23, tzinfo=UTC)


def test_date_is_read_whichever_way_round_the_attributes_are_written():
    page = _page('<meta content="2026-10-23T08:30:00+02:00" property="article:published_time">')
    assert header_of(page).published == datetime(2026, 10, 23, 6, 30, tzinfo=UTC)


def test_date_is_read_from_the_structured_data_of_the_page():
    page = _page('<script type="application/ld+json">{"@type": "Article", '
                 '"datePublished": "2026-11-02T09:00:00Z"}</script>')
    assert header_of(page).published == datetime(2026, 11, 2, 9, 0, tzinfo=UTC)


def test_date_is_read_from_the_first_time_tag_as_a_last_resort():
    page = _page("", '<time dateTime="2026-10-23">Oct 23</time><time datetime="2020-01-01">old</time>')
    assert header_of(page).published == datetime(2026, 10, 23, tzinfo=UTC)


def test_the_header_date_wins_over_a_time_tag():
    page = _page('<meta property="article:published_time" content="2026-11-20"/>',
                 '<time datetime="2019-05-05">related</time>')
    assert header_of(page).published == datetime(2026, 11, 20, tzinfo=UTC)


def test_a_date_that_cannot_be_read_is_no_date():
    assert header_of(_page('<meta property="article:published_time" content="last Tuesday"/>')).published is None
    assert header_of(_page("<title>No date here</title>")).published is None
    assert header_of("").published is None


def _client(handler):
    """A client factory whose requests are answered by `handler`."""
    return lambda: httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


def _public(_host: str) -> list[str]:
    """A resolver that answers every host with a public address."""
    return ["93.184.216.34"]


def test_fetch_head_returns_the_start_of_the_page_as_text():
    page = _page('<meta property="og:title" content="Shown"/>')
    head = fetch_head("https://example.org/a", resolver=_public, client_factory=_client(
        lambda request: httpx.Response(200, headers={"content-type": "text/html"}, text=page)))
    assert head == page
    assert fetch_title("https://example.org/a", resolver=_public, client_factory=_client(
        lambda request: httpx.Response(200, headers={"content-type": "text/html"}, text=page))) == "Shown"


def test_fetch_head_is_none_for_an_error_or_something_that_is_not_a_page():
    for response in (httpx.Response(404, headers={"content-type": "text/html"}, text="gone"),
                     httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF")):
        assert fetch_head("https://example.org/a", resolver=_public,
                          client_factory=_client(lambda request, r=response: r)) is None


def test_fetch_head_refuses_a_redirect_to_a_private_address():
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://192.168.1.10/admin"})

    def resolver(host: str) -> list[str]:
        return ["192.168.1.10"] if host.startswith("192.") else ["93.184.216.34"]

    assert fetch_head("https://example.org/a", resolver=resolver, client_factory=_client(handler)) is None
    assert asked == ["https://example.org/a"]


def test_a_date_out_of_the_range_of_dates_is_no_date_and_no_error():
    # Seen on real sites as a "zero date". Converting it to UTC leaves the range Python can hold.
    for odd in ("0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-05:00"):
        page = _page(f'<meta property="article:published_time" content="{odd}"/><title>Kept</title>')
        header = header_of(page)
        assert header.published is None and header.title == "Kept"


def test_a_page_of_unfinished_tags_gives_a_header_without_a_title():
    assert header_of("<meta " * 5000) .title is None
    assert page_name("<meta " * 5000) is None
