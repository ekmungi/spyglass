"""Try fixes: a fixed list of fixes chosen by the plain reason a source fails, run in order.

| Reason                          | Fixes tried, in order                                          |
|---------------------------------|----------------------------------------------------------------|
| did not answer / reported error | read again with a longer wait; once more after a short pause   |
| address not found               | look for the site's feed with the feed finder, from its site   |
| page did not hold a readable feed | look for the feed on that page; else offer a page source     |
| refused access                  | look for another feed of the same site                        |
| certificate                     | nothing: the certificate check is never skipped                |

A built-in and a page source only retry: an offered feed address cannot replace their address in
place. Every read goes through the guarded reader, in Python, with no AI model and no browser. A
retry that works keeps its outcome as a test; an offer changes nothing until the reader presses
"Use this address" or "Follow as a page source". The whole run stays within FIX_LIMIT seconds.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

from sqlmodel import Session, select

from spyglass_service import feed_discovery
from spyglass_service.feed_discovery import DiscoverResult
from spyglass_service.feed_registry import BUILTIN_SOURCES
from spyglass_service.models import Feed
from spyglass_service.radar import source_test
from spyglass_service.radar.actions.limits import run_within
from spyglass_service.radar.actions.registry import ActionError
from spyglass_service.radar.following import source_view
from spyglass_service.radar.page_links import link_key
from spyglass_service.radar.page_sources import is_page
from spyglass_service.radar.source_reasons import ReasonCode

logger = logging.getLogger(__name__)

# The whole run of "Try fixes", in seconds: one request the page waits for.
FIX_LIMIT = 60.0
# The first retry's longer wait (a collection waits 25 seconds), the pause before the second read,
# and the least time worth a second read: under it the second read is skipped.
FIRST_WAIT = 35.0
PAUSE = 3.0
MIN_SECOND = 10.0
# The least time worth testing a found feed before offering it.
MIN_TEST = 5.0
# How deep the feed finder looks: 1 also tries the usual feed addresses and the page's section links.
FIND_DEPTH = 1

# Each step in words, for the sentence that says what was tried.
_STEP_WORDS = {"retry": "read it again with a longer wait",
               "retry_again": "read it once more after a short pause",
               "find_feed": "looked for the site's feed"}
FIXED = "A new read worked, so the source works again."
OFFER_ADDRESS = "Spyglass found a feed of this site at another address. Check it, and use it if it is the right one."
OFFER_PAGE = "No feed was found, but the page lists articles. It can be followed as a page source instead."
OFFER_PAGE_IN_PLACE = ("No feed was found. This address now shows a page that lists articles. Following it as a "
                       "page source changes this row itself, and its name, kind, areas and stories stay.")
CERTIFICATE = ("The site's security certificate could not be checked. Spyglass never skips that check, "
               "so there is no fix to try.")
NO_FIX = "No fix fits this failure. The assistant can look into it."
NOT_FAILING = "This source is not failing, so there is nothing to fix."


@dataclass(frozen=True)
class FixOffer:
    """A found address to use ("address") or a page to follow as a page source ("page_source").

    `in_place` marks a page at the feed's own address: following it turns that row itself into a page
    source, because one address holds one source.
    """

    kind: Literal["address", "page_source"]
    address: str
    items: int
    newest_at: datetime | None
    in_place: bool = False


@dataclass(frozen=True)
class FixResult:
    """What "Try fixes" did: whether the source works again, the steps tried, an offer, the reason, a sentence."""

    fixed: bool
    tried: tuple[str, ...]
    offer: FixOffer | None
    reason_code: ReasonCode | None
    message: str


def _nothing_worked(tried: list[str]) -> str:
    """The sentence for a run in which no fix worked, naming what was tried."""
    words = [_STEP_WORDS[step] for step in tried if step in _STEP_WORDS]
    if not words:
        return NO_FIX
    said = words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]
    return f"Spyglass {said}; none of it worked. The assistant can look into it."


def _site_root(address: str) -> str:
    """The front page of an address's site, where the feed finder starts for a moved feed."""
    parts = urlsplit(address)
    return f"{parts.scheme}://{parts.netloc}/"


def _retries(session: Session, feed: Feed, code: ReasonCode, left: Callable[[], float],
             sleep: Callable[[float], None]) -> FixResult:
    """Read again with a longer wait, then once more after a pause while enough time remains."""
    tried: list[str] = []
    waits = [min(FIRST_WAIT, left())]
    while waits:
        result = source_test.test_source(session, feed, timeout=waits.pop())
        tried.append("retry" if len(tried) == 0 else "retry_again")
        if result.works:
            source_test.record_test(session, feed, result, datetime.now(UTC))
            return FixResult(True, tuple(tried), None, None, FIXED)
        code = result.reason_code or code
        if len(tried) == 1 and left() - PAUSE >= MIN_SECOND:
            sleep(PAUSE)
            waits.append(left())
    return FixResult(False, tuple(tried), None, code, _nothing_worked(tried))


def _find(session: Session, feed: Feed, start: str, discover: Callable, left: Callable[[], float]) -> DiscoverResult:
    """Run the feed finder from `start` within the time left; a failure or a timeout finds nothing."""
    others = {row.feed_url for row in session.exec(select(Feed)).all() if row.id != feed.id}
    try:
        return run_within(max(left(), 1.0), discover, start, FIND_DEPTH, registry_urls=others)
    except ActionError:
        return DiscoverResult()
    except Exception:  # noqa: BLE001 -- the feed finder reads outside pages; a failure finds nothing
        logger.warning("the feed finder failed for %s", start[:200], exc_info=True)
        return DiscoverResult()


def _offer_from(session: Session, feed: Feed, found: DiscoverResult, left: Callable[[], float],
                allow_page: bool, tried: list[str]) -> FixOffer | None:
    """The first found feed that is not followed yet and reads, or the page itself when allowed."""
    followed = {link_key(row.feed_url) for row in session.exec(select(Feed)).all() if row.id != feed.id}
    for candidate in found.candidates:
        # The feed's own address in another spelling (https, www) may be the fix; its very text is not.
        own = candidate.feed_url.strip() == feed.feed_url.strip()
        if own or candidate.already_subscribed or link_key(candidate.feed_url) in followed:
            continue
        if left() < MIN_TEST:
            break
        read = source_test.test_address(candidate.feed_url, expect="feed", timeout=min(FIRST_WAIT, left()))
        if read.works and link_key(read.feed_url or candidate.feed_url) not in followed:
            return FixOffer("address", read.feed_url or candidate.feed_url, read.items, read.newest_at)
    page = found.page
    if allow_page and page is not None and not found.page_followed and link_key(page.address) not in followed:
        tried.append("page_offer")
        # A page at the feed's own address (in any spelling) is followed by turning this row into it.
        in_place = link_key(page.address) == link_key(feed.feed_url)
        return FixOffer("page_source", page.address, page.count, None, in_place)
    return None


def _find_fix(session: Session, feed: Feed, code: ReasonCode, discover: Callable,
              left: Callable[[], float]) -> FixResult:
    """Look for the site's feed: from its front page for a moved or refused feed, on the page itself
    when it held no feed (and then offer the page as a page source when it lists articles)."""
    tried = ["find_feed"]
    start = feed.feed_url if code == "not_a_feed" else _site_root(feed.feed_url)
    found = _find(session, feed, start, discover, left)
    offer = _offer_from(session, feed, found, left, allow_page=code == "not_a_feed", tried=tried)
    if offer is None:
        return FixResult(False, tuple(tried), None, code, _nothing_worked(tried))
    message = OFFER_ADDRESS if offer.kind == "address" else OFFER_PAGE_IN_PLACE if offer.in_place else OFFER_PAGE
    return FixResult(False, tuple(tried), offer, code, message)


def try_fixes(session: Session, feed: Feed, *, limit: float = FIX_LIMIT,
              clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep,
              discover: Callable | None = None) -> FixResult:
    """Run the fixes that fit why a source fails, in order, stopping at the first that works.

    Args:
        session: Active database session.
        feed: The failing source's row.
        limit: Seconds the whole run may take.
        clock: Seconds now (tests pass a fake clock).
        sleep: Waits the pause between the two reads (tests pass a fake).
        discover: The feed finder (tests pass a fake); by default the feed finder of
            `feed_discovery`, looked up when the run starts. It reads through the guarded client.
    """
    discover = discover or feed_discovery.discover
    started = clock()

    def left() -> float:
        """Seconds that remain of the limit."""
        return limit - (clock() - started)

    view = source_view(session, feed.id)  # type: ignore[arg-type]
    code: ReasonCode | None = view.get("reason") if view else None
    if code is None:
        return FixResult(False, (), None, None, NOT_FAILING)
    if code == "certificate":
        return FixResult(False, (), None, code, CERTIFICATE)
    if code in ("no_answer", "site_error"):
        return _retries(session, feed, code, left, sleep)
    if feed.kind in BUILTIN_SOURCES or is_page(feed) or code == "other":
        return FixResult(False, (), None, code, NO_FIX)
    return _find_fix(session, feed, code, discover, left)
