"""The link rule of a page source: which links of a listing page are its articles.

A page source is a site without a feed whose listing page Spyglass reads itself. The rule is
fixed Python code, with no AI model and no network: it keeps the links on the same site whose
address continues the page's own address, groups them by how many parts follow that address,
and takes the largest group. The number of further parts is stored with the source as its
pattern, so that every later collection picks the same kind of address the reader was shown.

An article is known by its key, which is its address in one spelling: without `http` or `https`,
without `www.`, without a closing slash and without tracking parameters. A site that changes how
it writes its own address therefore does not make its articles look new.
"""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import parse_qsl, unquote, urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup

# Fewer same-shaped links than this is more often a menu than a list of articles.
MIN_LINKS = 3
# Titles shown when a page is offered: enough to recognise the list without filling the dialog.
TITLES_SHOWN = 5
# Article links read from one page. It is far below what a source remembers (page_state.SEEN_LIMIT),
# so every address a page lists fits on the seen list.
MAX_LINKS = 1000
# Longest link text kept as a title, and longest address looked at.
MAX_TEXT = 300
MAX_ADDRESS = 2000
# Query parameters that only track where a visitor came from; two links that differ in them
# are the same article.
_TRACKING_PREFIXES = ("utm_",)
_TRACKING_NAMES = frozenset({"fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid", "igshid",
                             "ref_src", "ref_url"})
# A session number some sites write into the path of every link when a visitor sends no cookie.
# It is new at every download, so with it every article would look new every time.
_SESSION_ID = re.compile(r";jsessionid=[^/;?#]*", re.IGNORECASE)
# Links to files that are never an article page.
_NOT_PAGES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".css", ".js", ".xml",
              ".rss", ".atom", ".json", ".zip", ".mp3", ".mp4")
# The ports an address does not need to name.
_DEFAULT_PORTS = (80, 443)


@dataclass(frozen=True)
class ArticleLink:
    """One article of a listing page: its complete address and the words of its link."""

    address: str
    text: str

    @property
    def key(self) -> str:
        """The article's identity: its address in one spelling (see `link_key`)."""
        return link_key(self.address)


@dataclass(frozen=True)
class PageOffer:
    """A listing page that can be followed: its address, its pattern and what it lists now.

    `depth` is the pattern: how many parts follow the page's address in an article's address.
    """

    address: str
    depth: int
    count: int
    titles: tuple[str, ...]


def _is_tracking(name: str) -> bool:
    """True for a query parameter that only tracks the visitor."""
    lowered = name.lower()
    return lowered in _TRACKING_NAMES or lowered.startswith(_TRACKING_PREFIXES)


def clean_address(href: str, base: str, *, keep_slash: bool = False) -> str | None:
    """A link as one complete web address, or None when it is not one.

    The part after `#`, tracking parameters, a session number in the path and a closing slash
    are dropped, so that two links to the same article give the same address.

    Args:
        href: The link as the page writes it (may be relative).
        base: The address of the page the link is on.
        keep_slash: Keep a closing slash. Used for the address of a listing page itself, which
            is downloaded again later: some sites answer only at the address with the slash.
    """
    raw = (href or "").strip()
    if not raw or raw.startswith("#"):
        return None
    # A browser reads a backslash as a slash and this code does not, so the two could disagree
    # about which site a link belongs to. Such a link is never an article.
    if "\\" in raw:
        return None
    try:
        parts = urlsplit(urljoin(base, raw))
        host = parts.hostname
        signed = parts.username is not None or parts.password is not None
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not host:
        return None
    if signed:
        return None  # an article link carries no user name; one that does is refused when fetched
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                       if not _is_tracking(k)])
    path = _SESSION_ID.sub("", parts.path)
    path = path if keep_slash and path.endswith("/") and path.strip("/") else path.rstrip("/")
    address = f"{parts.scheme.lower()}://{parts.netloc.lower()}{path}"
    address = f"{address}?{query}" if query else address
    return address if len(address) <= MAX_ADDRESS else None


def _site(host: str | None) -> str:
    """A host name without a leading `www.`; `www.example.org` and `example.org` are one site."""
    name = (host or "").lower()
    return name[4:] if name.startswith("www.") else name


def _path_parts(path: str) -> list[str]:
    """The parts of an address path, without empty ones."""
    return [part for part in path.split("/") if part]


def link_key(address: str) -> str:
    """An address in one spelling, to tell whether two addresses are the same article or page.

    `https://www.example.org/research/a/` and `http://example.org:443/research/a` both give
    `example.org/research/a`. Text that is not a web address, such as a key made earlier, is
    returned unchanged.
    """
    if not address.lower().startswith(("http://", "https://")):
        return address
    try:
        parts = urlsplit(address)
        port = parts.port
    except ValueError:
        return address
    host = _site(parts.hostname)
    if port and port not in _DEFAULT_PORTS:
        host = f"{host}:{port}"
    key = "/".join([host, *_path_parts(parts.path)])
    return f"{key}?{parts.query}" if parts.query else key


def is_followed(address: str, followed: Iterable[str]) -> bool:
    """True when one of the followed addresses is this page, however either is spelled."""
    key = link_key(address)
    return any(link_key(other) == key for other in followed)


def _name_from_address(address: str) -> str:
    """Words for a link that has none: the last part of its address, with spaces for dashes."""
    parts = _path_parts(urlsplit(address).path)
    words = " ".join(unquote(parts[-1]).replace("-", " ").replace("_", " ").split()) if parts else ""
    return (words[:1].upper() + words[1:])[:MAX_TEXT] or address


def links_below(html: str, page_url: str, base: str | None = None) -> list[tuple[int, ArticleLink]]:
    """Every link of the page that stays on its site and continues its address.

    Args:
        html: The downloaded page.
        page_url: The page's own address, which an article's address has to continue.
        base: The address the page was fetched at, from which relative links are completed;
            the page's own address when it is not given. The two differ when the site answers
            at another spelling of the address.

    Returns:
        (number of further parts, link) per article, in page order, at most MAX_LINKS. An
        article that the page links several times appears once, with the longest of its link texts.
    """
    page = urlsplit(clean_address(page_url, page_url) or "")
    site, own = _site(page.hostname), _path_parts(page.path)
    if not site:
        return []
    found: dict[str, tuple[int, str, str]] = {}
    for tag in BeautifulSoup(html or "", "html.parser").find_all("a", href=True):
        address = clean_address(str(tag.get("href")), base or page_url)
        if address is None:
            continue
        parts = urlsplit(address)
        path = _path_parts(parts.path)
        # "Continues the address" compares whole parts: /research-team is not below /research.
        if _site(parts.hostname) != site or len(path) <= len(own) or path[:len(own)] != own:
            continue
        if parts.path.lower().endswith(_NOT_PAGES):
            continue
        text = " ".join(tag.get_text(" ").split())[:MAX_TEXT]
        key = link_key(address)
        known = found.get(key)
        if known is None:
            if len(found) < MAX_LINKS:
                found[key] = (len(path) - len(own), address, text)
        elif len(text) > len(known[2]):
            found[key] = (known[0], known[1], text)
    return [(depth, ArticleLink(address, text)) for depth, address, text in found.values()]


def find_depth(html: str, page_url: str, base: str | None = None) -> int | None:
    """The pattern of a page: the number of further parts its largest group of links has.

    Two groups of the same size give the shallower one. None when no link continues the address.
    """
    sizes = Counter(depth for depth, _ in links_below(html, page_url, base))
    if not sizes:
        return None
    return max(sizes, key=lambda depth: (sizes[depth], -depth))


def article_links(html: str, page_url: str, depth: int, base: str | None = None) -> list[ArticleLink]:
    """The article links a stored pattern picks, in page order, each with words to show.

    A link without text is named from the last part of its address.
    """
    return [ArticleLink(link.address, link.text or _name_from_address(link.address))
            for found, link in links_below(html, page_url, base) if found == depth]


def offer_for(html: str, fetched_url: str) -> PageOffer | None:
    """What following this page would bring, or None when it lists fewer than MIN_LINKS articles.

    Args:
        html: The downloaded page.
        fetched_url: The address the page was fetched at, after redirects. The offer's address
            is that address without tracking parameters, which is what the source stores and
            downloads again; a closing slash is kept.
    """
    address = clean_address(fetched_url, fetched_url, keep_slash=True)
    if address is None:
        return None
    depth = find_depth(html, address, fetched_url)
    if depth is None:
        return None
    links = article_links(html, address, depth, fetched_url)
    if len(links) < MIN_LINKS:
        return None
    return PageOffer(address=address, depth=depth, count=len(links),
                     titles=tuple(link.text for link in links[:TITLES_SHOWN]))
