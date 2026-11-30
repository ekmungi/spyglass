"""Page sources: a site without a feed, followed by reading its listing page.

A page source is a row of the feed list whose format is "page" and whose address is the listing
page. The feed reader never receives it. Its own collector (`radar.sources.pages`) downloads the
page with one plain, guarded request, picks the article links with the stored pattern and stores
the ones it has not met. No AI model reads the page, and the reading browser is never started.
"""

import logging
from collections.abc import Callable

import httpx
from sqlmodel import Session, select

from spyglass_service import feed_discovery
from spyglass_service.feed_discovery import FetchOutcome
from spyglass_service.feed_http import PAGE_KIND, is_web_feed_address
from spyglass_service.feed_registry import NotAFeedError, _host_from_url
from spyglass_service.models import Feed
from spyglass_service.radar import netguard
from spyglass_service.radar.page_header import page_name
from spyglass_service.radar.page_links import article_links, find_depth, link_key, offer_for
from spyglass_service.radar.page_state import PageState, load_state, save_state

logger = logging.getLogger(__name__)

# The name a page source's stories are stored under. (Its row's format is feed_http.PAGE_KIND.)
ITEM_SOURCE = "page"
# A failure is stored on the row as this prefix and a code, e.g. "page:blocked".
ERROR_PREFIX = "page:"
# The code for a page that downloads but lists no article the stored pattern picks.
NO_LIST = "no_list"

# Why a page cannot be followed, said when the reader tries to add it.
NOT_A_LIST = ("No feed and no list of articles were found on this page. Some pages can only be "
              "read by a browser, which Spyglass does not do for pages yet.")
NOT_ON_THE_WEB = "Spyglass follows pages on the web only."
# What the Following page says about a page source that fails, by the stored code.
_COULD_NOT = "The page could not be read: "
_FAILURES = {
    NO_LIST: "The page no longer lists articles the way it did when the source was added.",
    "blocked": _COULD_NOT + "the site refused access.",
    "private": _COULD_NOT + "its address is on this computer or on a private network.",
    "not_html": _COULD_NOT + "the address no longer answers with a web page.",
    "too_large": _COULD_NOT + "it is too large.",
    "http_error": _COULD_NOT + "the site reported an error.",
    "network_error": _COULD_NOT + "the site did not answer.",
}
_OTHER_FAILURE = _COULD_NOT + "something went wrong while reading it."
# The kind a refusal carries to the add-source form, by the download's code.
_REFUSAL_KINDS = {"blocked": "blocked", "private": "blocked", "network_error": "unreachable"}

# Downloads one listing page: address -> outcome. Tests pass a stand-in.
Fetch = Callable[[str], FetchOutcome]


def is_page(feed: Feed) -> bool:
    """True for a row of the feed list that is a page source."""
    return feed.kind == PAGE_KIND


def failure_sentence(error: str | None) -> str:
    """The sentence shown for a stored failure of a page source."""
    code = (error or "").removeprefix(ERROR_PREFIX)
    return _FAILURES.get(code, _OTHER_FAILURE)


def default_fetch(url: str) -> FetchOutcome:
    """Download a listing page with one plain request under the bounds of feed finding.

    Public addresses only on every redirect, at most 2 MB, reads only. A refused private address
    is told apart from a site that did not answer.
    """
    client = netguard.page_client(timeout=httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0))
    try:
        outcome = feed_discovery.fetch_page(url, client)
        if outcome.reason_code is not None and netguard.was_blocked(client):
            return FetchOutcome(html=None, final_url=None, reason_code="private")
        return outcome
    finally:
        client.close()


def add_page_source(session: Session, url: str, *, name: str | None = None,
                    fetch: Fetch | None = None) -> Feed:
    """Download a listing page, apply the link rule and store the page as a source.

    The page is downloaded here once more, so the pattern never comes from the request. A page
    that is already followed keeps its row, its name and its seen list.

    Args:
        session: Active database session.
        url: The address the reader typed.
        name: A name of the reader's own; without it the page's title or its site names the source.
        fetch: Replacement for the download (tests).

    Returns:
        The existing or newly created row.

    Raises:
        NotAFeedError: The address is not on the web, the page could not be downloaded, or it
            lists fewer articles than the rule needs. Its `reason` is a plain sentence.
    """
    if not is_web_feed_address(url):
        raise NotAFeedError(url, "local_file", NOT_ON_THE_WEB)
    outcome = (fetch or default_fetch)(url.strip())
    if outcome.reason_code is not None:
        raise NotAFeedError(url, _REFUSAL_KINDS.get(outcome.reason_code, "not_a_page"),
                            failure_sentence(outcome.reason_code))
    offer = offer_for(outcome.html or "", outcome.final_url or url)
    if offer is None:
        raise NotAFeedError(url, "not_a_page", NOT_A_LIST)
    # The same page under another spelling of its address (www, a closing slash) is the same source.
    key = link_key(offer.address)
    existing = next((row for row in session.exec(select(Feed)).all() if link_key(row.feed_url) == key), None)
    if existing is not None:
        return existing
    given = (name or "").strip()
    feed = Feed(feed_url=offer.address, name=given or page_name(outcome.html)
                or _host_from_url(offer.address), kind=PAGE_KIND, added_via="manual", enabled=True,
                name_overridden=bool(given))
    session.add(feed)
    session.commit()
    session.refresh(feed)
    # Written even when a document of that number exists: the database gives a removed source's
    # number to the next one, and a new source must not inherit an old seen list.
    save_state(session, feed.id, PageState(depth=offer.depth))  # type: ignore[arg-type]
    session.refresh(feed)
    return feed


def check_page(session: Session, feed: Feed, *, fetch: Fetch | None = None) -> dict:
    """Read a stored page source once and say whether it works; nothing stored changes.

    Returns:
        {"works", "items" (article links the stored pattern picks now), "newest" (always None: a
        listing page states no dates), "title" (the page's own title), "reason" (one sentence
        when it does not work), "code" (the download's failure code, or NO_LIST; None when it
        works)}.
    """
    outcome = (fetch or default_fetch)(feed.feed_url)
    if outcome.reason_code is not None:
        return {"works": False, "items": 0, "newest": None, "title": None,
                "reason": failure_sentence(outcome.reason_code), "code": outcome.reason_code}
    html, fetched = outcome.html or "", outcome.final_url or feed.feed_url
    state = load_state(session, feed.id) if feed.id is not None else None
    depth = state.depth if state else find_depth(html, feed.feed_url, fetched)
    links = article_links(html, feed.feed_url, depth, fetched) if depth else []
    return {"works": bool(links), "items": len(links), "newest": None, "title": page_name(html),
            "reason": None if links else failure_sentence(NO_LIST), "code": None if links else NO_LIST}
