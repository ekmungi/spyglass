"""A first guess at who speaks in a source, from its address and title.

The lists below are a first guess that the reader can change: the page only suggests the kind, and
the reader sets it. The lists are short on purpose and hold only hosts that can be named with
confidence. `organisations` (a company speaking about itself) is never guessed, because a company's
own site cannot be told from its address. A host matches when it equals an entry or ends with
".<entry>", so `myarxiv.org` does not match `arxiv.org`.
"""

import re
from urllib.parse import urlsplit

from spyglass_service.feed_http import BUILTIN_ADDRESS_PREFIX

# Kind -> hosts (and host endings), checked in this order: the first kind that matches wins. Authorities
# come last so that a specific journal host under a government domain (PubMed) is research.
KIND_HOSTS: dict[str, tuple[str, ...]] = {
    # Journals and preprint servers.
    "research": ("arxiv.org", "biorxiv.org", "medrxiv.org", "ssrn.com", "openreview.net", "nature.com",
                 "science.org", "thelancet.com", "nejm.org", "jamanetwork.com", "sciencedirect.com",
                 "springer.com", "wiley.com", "ncbi.nlm.nih.gov", "rsna.org", "plos.org", "bmj.com",
                 "cell.com", "frontiersin.org", "mdpi.com", "acm.org", "ieee.org"),
    # Personal sites, newsletters and communities.
    "voices": ("substack.com", "medium.com", "news.ycombinator.com", "reddit.com", "github.io",
               "wordpress.com", "blogspot.com", "dev.to", "lobste.rs", "hashnode.dev"),
    # A short list of well-known news and trade outlets.
    "news": ("reuters.com", "apnews.com", "bbc.co.uk", "bbc.com", "theguardian.com", "nytimes.com",
             "ft.com", "wsj.com", "bloomberg.com", "techcrunch.com", "theverge.com", "wired.com",
             "arstechnica.com", "technologyreview.com", "venturebeat.com", "statnews.com",
             "fiercebiotech.com", "fiercehealthcare.com", "medtechdive.com", "healthcareitnews.com",
             "auntminnie.com", "radiologybusiness.com"),
    # Bodies that make or enforce rules: governments, regulators, courts and parliaments.
    "authorities": ("gov", "gov.uk", "gov.au", "gc.ca", "mil", "europa.eu", "who.int", "un.org",
                    "nhs.uk", "parliament.uk", "supremecourt.uk", "bundestag.de", "bfarm.de"),
}
# The built-in services, by their kind of entry.
BUILTIN_KINDS = {"hacker_news": "voices", "community_papers": "research"}
# A title with one of these words is a journal or a proceedings.
_RESEARCH_TITLE = re.compile(r"\b(journal|proceedings)\b", re.IGNORECASE)
# "pubmed" appears in the host of the PubMed feeds.
_RESEARCH_HOST_WORDS = ("pubmed",)


def _host(address: str) -> str:
    """The lower-case host name of an address, or an empty text when it has none."""
    try:
        return (urlsplit((address or "").strip()).hostname or "").lower().rstrip(".")
    except ValueError:  # a malformed address, such as an unclosed bracket
        return ""


def _matches(host: str, entries: tuple[str, ...]) -> bool:
    """Whether `host` equals an entry or ends with a dot and an entry."""
    return any(host == entry or host.endswith("." + entry) for entry in entries)


def suggest_kind(address: str, title: str | None) -> str | None:
    """One of the five kinds for a source, or None when its address and title do not tell.

    A built-in service gets its own kind (Hacker News voices, community papers research). A web
    address is matched by host against `KIND_HOSTS`; a title with "Journal" or "Proceedings" suggests
    research when the host told nothing.
    """
    if (address or "").startswith(BUILTIN_ADDRESS_PREFIX):
        return BUILTIN_KINDS.get(address[len(BUILTIN_ADDRESS_PREFIX):])
    host = _host(address)
    if host:
        for kind, entries in KIND_HOSTS.items():
            if _matches(host, entries):
                return kind
        if any(word in host for word in _RESEARCH_HOST_WORDS):
            return "research"
    if title and _RESEARCH_TITLE.search(title):
        return "research"
    return None
