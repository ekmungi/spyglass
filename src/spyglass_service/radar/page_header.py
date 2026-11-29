"""What a page states about itself: its title, its name and its publication date.

A page source learns an article's title and date from the article's own page, because a listing
page shows them in a form no fixed rule can rely on. The date is looked for in three places, in
this order: the `article:published_time` line of the header, a `datePublished` in the page's
structured data, and the first `<time>` tag that carries a date. Titles are read with the HTML
reader and not with a search pattern, because these pages come from outside and a pattern can
take very long on a page built to make it so. Nothing here uses the network.
"""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime

from bs4 import BeautifulSoup

# Header lines that state when the article was published, by the name they carry.
_DATE_NAMES = frozenset({"article:published_time", "og:article:published_time", "datepublished",
                         "date", "pubdate", "publish-date", "dc.date", "dc.date.issued"})
_STRUCTURED_DATE = re.compile(r'"datePublished"\s*:\s*"([^"]{4,40})"')
# Longest title kept.
MAX_TITLE = 500
# How much of a listing page is read for its name; the title stands near the top.
NAME_SCAN_CHARS = 200_000
_REPLACEMENT = "�"


@dataclass(frozen=True)
class ArticleHeader:
    """The title and the publication date of an article page; either may be missing."""

    title: str | None
    published: datetime | None


def parse_date(text: str | None) -> datetime | None:
    """A date or a date with a time, as written in a page, as an aware UTC datetime; else None.

    A date without a time is the start of that day. A time without a zone is read as UTC. A date
    that leaves the range of dates when it is converted, such as a "zero date" with a zone, is
    no date.
    """
    raw = (text or "").strip()
    if not raw:
        return None
    try:
        when = datetime.fromisoformat(raw)
    except ValueError:
        try:
            day = date.fromisoformat(raw[:10])
        except ValueError:
            return None
        when = datetime(day.year, day.month, day.day)
    try:
        return when.replace(tzinfo=UTC) if when.tzinfo is None else when.astimezone(UTC)
    except (OverflowError, ValueError):
        return None


def _plain(text: object) -> str | None:
    """Text from a page on one line, without the replacement character, or None when empty."""
    words = " ".join(str(text or "").split()).replace(_REPLACEMENT, "")
    return words[:MAX_TITLE] or None


def _shared_title(soup: BeautifulSoup) -> str | None:
    """The title a page gives for sharing (`og:title`), or None."""
    tag = soup.find("meta", attrs={"property": "og:title"})
    return _plain(tag.get("content")) if tag is not None else None


def _window_title(soup: BeautifulSoup) -> str | None:
    """The page's `<title>`, or None."""
    return _plain(soup.title.get_text()) if soup.title is not None else None


def _header_date(soup: BeautifulSoup) -> datetime | None:
    """The publication date a `<meta>` line of the page states, or None."""
    for tag in soup.find_all("meta"):
        name = str(tag.get("property") or tag.get("name") or tag.get("itemprop") or "").lower()
        if name in _DATE_NAMES:
            when = parse_date(str(tag.get("content") or ""))
            if when is not None:
                return when
    return None


def _time_tag_date(soup: BeautifulSoup) -> datetime | None:
    """The date of the first `<time>` tag that carries one, or None."""
    for tag in soup.find_all("time"):
        when = parse_date(str(tag.get("datetime") or ""))
        if when is not None:
            return when
    return None


def page_name(page: str | None) -> str | None:
    """A name for a page as a whole: its `<title>`, else its `og:title`.

    The window title of a listing page usually names the site as well ("Research | Example"),
    while its `og:title` is often one word, so the order is the reverse of an article's title.
    """
    soup = BeautifulSoup((page or "")[:NAME_SCAN_CHARS], "html.parser")
    return _window_title(soup) or _shared_title(soup)


def header_of(page: str | None) -> ArticleHeader:
    """The title and the publication date of an article page.

    Args:
        page: The page as text, or its first part; None or empty gives a header without either.
    """
    text = page or ""
    soup = BeautifulSoup(text, "html.parser")
    published = _header_date(soup)
    if published is None:
        match = _STRUCTURED_DATE.search(text)
        published = parse_date(match.group(1)) if match else None
    if published is None:
        published = _time_tag_date(soup)
    return ArticleHeader(title=_shared_title(soup) or _window_title(soup), published=published)
