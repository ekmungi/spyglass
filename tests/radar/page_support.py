"""Helpers for the page-source tests: listing pages, article pages and stand-ins for the network."""

from datetime import UTC, datetime

from spyglass_service.feed_discovery import FetchOutcome

PAGE = "https://www.example.org/research"
NOW = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)


def address(slug: str) -> str:
    """The address of the article `slug` below PAGE."""
    return f"{PAGE}/{slug}"


def key(slug: str) -> str:
    """The identity a story of the article `slug` is stored under: its address in one spelling."""
    return f"example.org/research/{slug}"


def listing(*slugs: str, title: str = "Example Research") -> str:
    """A listing page with a menu, a footer and one link per article slug."""
    links = "".join(f'<a href="/research/{slug}">Link to {slug}</a>' for slug in slugs)
    return (f"<html><head><title>{title}</title></head><body>"
            f'<a href="/">Home</a><a href="/news">News</a>{links}<a href="/legal/terms">Terms</a>'
            "</body></html>")


def article(title: str | None = None, published: str | None = None) -> str:
    """An article page whose header states the given title and date (either may be left out)."""
    head = f'<meta property="og:title" content="{title}"/>' if title else ""
    head += f'<meta property="article:published_time" content="{published}"/>' if published else ""
    return f"<html><head>{head}</head><body>Text</body></html>"


def fetch_of(pages: dict[str, str | None], calls: list[str] | None = None):
    """A listing fetch that answers from `pages`; None or a missing address is a refused download."""
    def fetch(url: str) -> FetchOutcome:
        if calls is not None:
            calls.append(url)
        html = pages.get(url)
        if html is None:
            return FetchOutcome(html=None, final_url=None, reason_code="blocked")
        return FetchOutcome(html=html, final_url=url, reason_code=None)
    return fetch


def heads_of(pages: dict[str, str], calls: list[str] | None = None):
    """An article-header read that answers from `pages`; a missing address cannot be read."""
    def read_head(url: str) -> str | None:
        if calls is not None:
            calls.append(url)
        return pages.get(url)
    return read_head
