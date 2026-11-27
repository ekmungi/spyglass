"""Tests for the first guess at who speaks in a source, from its address and title."""

import pytest

from spyglass_service.radar.kind_hints import KIND_HOSTS, suggest_kind
from spyglass_service.radar.source_ties import SOURCE_KINDS


@pytest.mark.parametrize("address, expected", [
    ("https://www.fda.gov/rss.xml", "authorities"),
    ("https://www.gov.uk/government/organisations/mhra.atom", "authorities"),
    ("https://www.ema.europa.eu/en/rss.xml", "authorities"),
    ("https://europa.eu/feed", "authorities"),
    ("https://www.who.int/rss-feeds/news-english.xml", "authorities"),
    ("https://www.parliament.uk/feed", "authorities"),
    ("https://arxiv.org/rss/cs.AI", "research"),
    ("https://www.biorxiv.org/rss/medrxiv", "research"),
    ("https://www.nature.com/nature.rss", "research"),
    ("https://www.thelancet.com/rssfeed/lancet_current.xml", "research"),
    ("https://pubmed.ncbi.nlm.nih.gov/rss/search/abc", "research"),
    ("https://pubs.rsna.org/action/showFeed", "research"),
    ("https://jamanetwork.com/rss/site_3/67.xml", "research"),
    ("https://someone.substack.com/feed", "voices"),
    ("https://medium.com/feed/@someone", "voices"),
    ("https://news.ycombinator.com/rss", "voices"),
    ("https://www.reddit.com/r/medicalimaging/.rss", "voices"),
    ("https://someone.github.io/atom.xml", "voices"),
    ("https://www.statnews.com/feed/", "news"),
    ("https://techcrunch.com/feed/", "news"),
    ("https://www.reuters.com/rssfeed", "news"),
])
def test_known_hosts_give_their_kind(address, expected) -> None:
    assert suggest_kind(address, None) == expected


@pytest.mark.parametrize("address", [
    "https://example.com/feed", "https://www.acme-imaging.com/news.xml",  # a company's own site: never guessed
    "https://notgov.com/feed", "https://fakearxiv.org/feed", "https://gov.example.com/feed",
    "https://example.com/gov", "not an address", "", "https://[broken",
])
def test_an_address_that_tells_nothing_gives_none(address) -> None:
    assert suggest_kind(address, None) is None


def test_a_host_must_match_a_whole_label_not_just_end_with_the_same_letters() -> None:
    assert suggest_kind("https://myarxiv.org/feed", None) is None
    assert suggest_kind("https://sub.arxiv.org/feed", None) == "research"


@pytest.mark.parametrize("title", ["Journal of Medical Imaging", "Proceedings of the SPIE", "the journal of x"])
def test_a_title_with_journal_or_proceedings_gives_research(title) -> None:
    assert suggest_kind("https://example.com/feed", title) == "research"


def test_a_title_alone_never_gives_another_kind_and_a_known_host_wins_over_the_title() -> None:
    assert suggest_kind("https://example.com/feed", "Daily News") is None
    assert suggest_kind("https://example.com/feed", "A Journalist blog") is None
    assert suggest_kind("https://someone.substack.com/feed", "Journal of my week") == "voices"


def test_the_two_built_in_services_have_their_own_kind() -> None:
    assert suggest_kind("spyglass-builtin:hacker_news", "Hacker News") == "voices"
    assert suggest_kind("spyglass-builtin:community_papers", "Community papers") == "research"
    assert suggest_kind("spyglass-builtin:something_else", None) is None


def test_the_lists_use_only_the_five_kinds_and_never_organisations() -> None:
    assert set(KIND_HOSTS) <= set(SOURCE_KINDS) - {"organisations"}
