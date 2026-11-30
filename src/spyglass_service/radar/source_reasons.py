"""One shared set of reasons why a source could not be read.

A stored feed failure, a feed test, a page check and a built-in's collection each describe a failure
in their own words. They are all mapped here to one reason code from a short fixed set, so the row's
sentence and the fixes offered for it read the same reason whatever kind of source failed. The raw
failure text itself is never shown on the page (it is kept for the log).
"""

import re
from typing import Literal, get_args

ReasonCode = Literal["no_answer", "site_error", "not_found", "refused", "certificate", "not_a_feed", "other"]
REASON_CODES: tuple[str, ...] = get_args(ReasonCode)

# The plain phrase of each reason, as the Following page says it after "could not be read: ".
_PHRASES: dict[str, str] = {
    "no_answer": "the site did not answer",
    "site_error": "the site reported an error",
    "not_found": "the address was not found",
    "refused": "the site refused access",
    "certificate": "the site's security certificate could not be checked",
    "not_a_feed": "the page did not hold a readable feed",
    "other": "something went wrong while reading it",
}

# What a failure text says: (words that may appear in it, HTTP statuses it may name, the reason they
# mean), first match wins. The certificate comes first, because a certificate failure often also
# mentions the connection. Statuses are matched as whole numbers, so a longer number (a port, a
# duration) is not read as one.
_TABLE: tuple[tuple[tuple[str, ...], re.Pattern[str] | None, ReasonCode], ...] = (
    (("certificate", "ssl"), None, "certificate"),
    (("not found", "gone"), re.compile(r"\b(404|410)\b"), "not_found"),
    (("forbidden", "unauthorized", "too many requests"), re.compile(r"\b(401|403|429)\b"), "refused"),
    (("timeout", "timed out", "connecterror", "connect error", "getaddrinfo", "name or service",
      "connection", "unreachable", "no route"), None, "no_answer"),
    (("service unavailable", "server error", "bad gateway", "gateway"), None, "site_error"),
    (("parse", "xml", "not a feed", "bad feed", "malformed", "mismatched", "syntax"), None, "not_a_feed"),
)
# Any other 5xx status means the site reported an error; it is checked after the words, as before.
_SERVER_STATUS = re.compile(r"\b5\d\d\b")
# A page check's own codes (feed_discovery and page_sources) and the reason each one means.
_PAGE_CODES: dict[str, ReasonCode] = {
    "no_list": "not_a_feed",
    "not_html": "not_a_feed",
    "too_large": "not_a_feed",
    "blocked": "refused",
    "network_error": "no_answer",
    "http_error": "site_error",
}
# A stored page failure carries this prefix before its code (page_sources.ERROR_PREFIX).
_PAGE_PREFIX = "page:"


def reason_from_text(raw: str | None) -> ReasonCode:
    """The reason a raw failure text gives (an exception's text, a stored error, a run's detail).

    Args:
        raw: The failure text, or None when no text was kept.

    Returns:
        One reason code; "other" when nothing in the text is recognised, or there is no text.
    """
    text = " ".join((raw or "").split()).casefold()
    if not text:
        return "other"
    for words, status, code in _TABLE:
        if any(word in text for word in words) or (status is not None and status.search(text)):
            return code
    return "site_error" if _SERVER_STATUS.search(text) else "other"


def reason_from_page_code(error: str | None) -> ReasonCode:
    """The reason a page check's code gives ("blocked", "page:no_list", ...); "other" when unknown.

    A refused private address maps to "other": no fix can make it public, and the row says so in
    its own sentence.
    """
    code = (error or "").removeprefix(_PAGE_PREFIX)
    return _PAGE_CODES.get(code, "other")


def reason_phrase(code: ReasonCode | str) -> str:
    """The plain phrase of a reason code, as the page shows it; an unknown code reads as "other"."""
    return _PHRASES.get(code, _PHRASES["other"])
