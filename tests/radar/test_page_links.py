"""The link rule of a page source: which links of a listing page are its articles."""

from spyglass_service.radar.page_links import (
    MAX_LINKS,
    MIN_LINKS,
    TITLES_SHOWN,
    article_links,
    clean_address,
    find_depth,
    is_followed,
    link_key,
    links_below,
    offer_for,
)
from spyglass_service.radar.page_state import SEEN_LIMIT

PAGE = "https://www.example.org/research"


def _listing(*links: tuple[str, str]) -> str:
    """A page whose body holds the given (href, text) links, in order."""
    anchors = "".join(f'<a href="{href}">{text}</a>' for href, text in links)
    return f"<html><head><title>Research</title></head><body>{anchors}</body></html>"


MENU = (("/", "Home"), ("/news", "News"), ("/careers", "Careers"), ("/research", "Research"))
FOOTER = (("/legal/privacy", "Privacy"), ("https://social.example.com/us", "Follow us"))
ARTICLES = (("/research/first-study", "First study"), ("/research/second-study", "Second study"),
            ("/research/third-study", "Third study"), ("/research/fourth-study", "Fourth study"))
TEAMS = (("/research/team/alignment", "Alignment team"), ("/research/team/policy", "Policy team"))


def test_clean_address_makes_a_relative_link_complete():
    assert clean_address("/research/a", PAGE) == "https://www.example.org/research/a"


def test_clean_address_drops_the_part_after_the_hash():
    assert clean_address("/research/a#results", PAGE) == "https://www.example.org/research/a"


def test_clean_address_drops_tracking_parameters_and_keeps_the_others():
    cleaned = clean_address("/research/a?utm_source=mail&id=7&utm_campaign=x&fbclid=abc", PAGE)
    assert cleaned == "https://www.example.org/research/a?id=7"


def test_clean_address_treats_a_trailing_slash_as_the_same_address():
    assert clean_address("/research/a/", PAGE) == clean_address("/research/a", PAGE)


def test_clean_address_refuses_what_is_not_a_web_address():
    for href in ("mailto:someone@example.org", "javascript:void(0)", "tel:+49123", "", "#top",
                 "file:///C:/secret.txt"):
        assert clean_address(href, PAGE) is None


def test_links_below_keeps_only_links_that_continue_the_page_address():
    found = links_below(_listing(*MENU, *ARTICLES, *FOOTER), PAGE)
    assert [link.address for _, link in found] == [
        f"https://www.example.org{href}" for href, _ in ARTICLES]
    assert {depth for depth, _ in found} == {1}


def test_links_below_drops_an_address_that_only_starts_with_the_same_letters():
    found = links_below(_listing(("/research-team", "The team"), ("/researchers/a", "A")), PAGE)
    assert found == []


def test_links_below_counts_www_and_no_www_as_the_same_site():
    html = _listing(("https://example.org/research/a", "A"), ("https://other.org/research/b", "B"))
    assert [link.address for _, link in links_below(html, PAGE)] == ["https://example.org/research/a"]


def test_links_below_keeps_one_entry_per_address_with_the_longest_text():
    html = _listing(("/research/a", ""), ("/research/a?utm_source=x", "A study of things"),
                    ("/research/a/", "Read"))
    found = links_below(html, PAGE)
    assert len(found) == 1
    assert found[0][1].text == "A study of things"


def test_links_below_reads_the_page_address_with_a_trailing_slash_the_same_way():
    html = _listing(*ARTICLES)
    assert links_below(html, PAGE + "/") == links_below(html, PAGE)


def test_find_depth_takes_the_largest_group_of_links():
    assert find_depth(_listing(*MENU, *ARTICLES, *TEAMS, *FOOTER), PAGE) == 1
    deep = tuple((f"/research/2026/study-{n}", f"Study {n}") for n in range(5))
    assert find_depth(_listing(*ARTICLES[:2], *deep), PAGE) == 2


def test_find_depth_prefers_the_shallower_group_when_two_are_the_same_size():
    html = _listing(*ARTICLES[:2], *TEAMS)
    assert find_depth(html, PAGE) == 1


def test_find_depth_is_none_for_a_page_without_links_below_it():
    assert find_depth(_listing(*MENU, *FOOTER), PAGE) is None


def test_article_links_keeps_the_links_of_the_stored_depth_in_page_order():
    html = _listing(*MENU, ARTICLES[0], TEAMS[0], *ARTICLES[1:], *FOOTER)
    assert [link.text for link in article_links(html, PAGE, 1)] == [text for _, text in ARTICLES]
    assert [link.text for link in article_links(html, PAGE, 2)] == ["Alignment team"]


def test_offer_for_describes_a_page_that_lists_articles():
    offer = offer_for(_listing(*MENU, *ARTICLES, *TEAMS, *FOOTER), PAGE)
    assert offer is not None
    assert (offer.address, offer.depth, offer.count) == (PAGE, 1, len(ARTICLES))
    assert offer.titles == tuple(text for _, text in ARTICLES)


def test_offer_for_shows_at_most_five_titles_and_counts_them_all():
    many = tuple((f"/research/study-{n}", f"Study {n}") for n in range(9))
    offer = offer_for(_listing(*many), PAGE)
    assert offer is not None
    assert offer.count == 9
    assert len(offer.titles) == TITLES_SHOWN == 5


def test_offer_for_refuses_a_page_with_fewer_than_three_article_links():
    assert MIN_LINKS == 3
    assert offer_for(_listing(*MENU, *ARTICLES[:2], *FOOTER), PAGE) is None
    assert offer_for(_listing(*MENU, *ARTICLES[:3]), PAGE) is not None


def test_offer_for_names_a_link_without_text_from_its_address():
    html = _listing(("/research/first-study", ""), ("/research/second_study", " "),
                    ("/research/third-study", "Third study"))
    offer = offer_for(html, PAGE)
    assert offer is not None
    assert offer.titles == ("First study", "Second study", "Third study")


def test_link_text_is_plain_words_on_one_line():
    html = ('<a href="/research/a"><span>Policy</span>\n  <h3>A <b>bold</b> claim</h3></a>'
            '<a href="/research/b">B</a><a href="/research/c">C</a>')
    assert article_links(html, PAGE, 1)[0].text == "Policy A bold claim"


def test_a_site_root_can_be_the_listing_page():
    html = _listing(("/first-post", "First"), ("/second-post", "Second"), ("/third-post", "Third"),
                    ("/tags/x/y", "Tag"))
    offer = offer_for(html, "https://blog.example.org/")
    assert offer is not None
    assert (offer.depth, offer.count) == (1, 3)


def test_relative_links_are_completed_from_the_address_the_page_was_fetched_at():
    # The stored address has no closing slash; the site answers at the address with one, and its
    # relative links are meant from there.
    html = _listing(("first-post", "First"), ("second-post", "Second"), ("third-post", "Third"))
    stored, fetched = "https://example.org/blog", "https://example.org/blog/"
    links = article_links(html, stored, 1, base=fetched)
    assert [link.address for link in links] == [
        "https://example.org/blog/first-post", "https://example.org/blog/second-post",
        "https://example.org/blog/third-post"]
    assert find_depth(html, stored, base=fetched) == 1
    # The source stores the address the site answered at, closing slash included, so that the
    # next download asks for the same address.
    assert offer_for(html, fetched).address == fetched


def test_one_article_has_one_key_however_the_site_spells_its_address():
    spellings = ("https://www.example.org/research/a", "http://example.org/research/a/",
                 "https://example.org:443/research/a?utm_source=x", "https://WWW.Example.org/research/a#top")
    assert {link_key(clean_address(spelling, PAGE)) for spelling in spellings} == {"example.org/research/a"}
    assert link_key("example.org/research/a") == "example.org/research/a"
    assert link_key("https://example.org:8443/research/a?id=7") == "example.org:8443/research/a?id=7"
    assert ArticleLinkKey("https://www.example.org/research/a") == "example.org/research/a"


def ArticleLinkKey(address: str) -> str:  # noqa: N802 -- reads as the property it checks
    """The key of an article link with the given address."""
    return article_links(f'<a href="{address}">x</a>', PAGE, 1)[0].key


def test_a_session_number_in_the_path_is_not_part_of_the_address():
    # Sites that get no cookie back write a session number into every link, a new one each time.
    assert clean_address("/research/a;jsessionid=ABC123?id=7", PAGE) == "https://www.example.org/research/a?id=7"
    assert clean_address("/research/a;JSESSIONID=x.y-z", PAGE) == "https://www.example.org/research/a"


def test_the_offer_keeps_the_closing_slash_the_site_answered_with():
    html = _listing(*ARTICLES)
    assert offer_for(html, PAGE + "/").address == PAGE + "/"
    assert offer_for(html, PAGE + "/?utm_source=x#top").address == PAGE + "/"
    assert offer_for(html, PAGE).address == PAGE
    assert offer_for(html, PAGE + "/").count == len(ARTICLES)


def test_a_page_is_followed_under_any_spelling_of_its_address():
    assert is_followed(PAGE + "/", {"https://example.org/research"})
    assert is_followed(PAGE, {"spyglass-builtin:hacker_news", "http://www.example.org/research/"})
    assert not is_followed(PAGE, {"https://example.org/news", "spyglass-builtin:hacker_news"})
    assert not is_followed(PAGE, set())


def test_a_very_long_list_is_read_up_to_a_limit_below_what_a_source_remembers():
    many = tuple((f"/research/study-{n}", f"Study {n}") for n in range(MAX_LINKS + 20))
    assert len(links_below(_listing(*many), PAGE)) == MAX_LINKS
    assert MAX_LINKS < SEEN_LIMIT


def test_an_address_with_a_backslash_is_refused():
    # A browser reads a backslash as a slash, so it would open this link on evil.example.
    assert clean_address("https://evil.example\\@www.example.org/research/study", PAGE) is None
    assert clean_address("/research\\study", PAGE) is None


def test_an_address_with_a_user_name_or_a_password_is_refused():
    assert clean_address("https://reader@www.example.org/research/study", PAGE) is None
    assert clean_address("https://reader:secret@www.example.org/research/study", PAGE) is None


def test_a_link_that_a_browser_opens_on_another_site_is_not_an_article():
    hostile = ("https://evil.example\\@www.example.org/research/hostile-study", "A new study")
    honest = tuple((f"/research/study-{n}", f"Study {n}") for n in range(MIN_LINKS))
    found = [link.address for _depth, link in links_below(_listing(hostile, *honest), PAGE)]
    assert len(found) == MIN_LINKS
    assert not any("evil.example" in address for address in found)
