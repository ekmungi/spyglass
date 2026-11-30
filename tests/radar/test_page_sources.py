"""Adding a page source, its stored document and the test of a stored page."""

import pytest
from sqlmodel import Session, select

from spyglass_service.feed_discovery import FetchOutcome
from spyglass_service.feed_registry import NotAFeedError
from spyglass_service.models import Feed
from spyglass_service.radar.models import RadarDoc
from spyglass_service.radar.page_sources import PAGE_KIND, add_page_source, check_page, is_page
from spyglass_service.radar.page_state import (
    SEEN_LIMIT,
    PageState,
    delete_state,
    load_state,
    save_state,
    state_key,
)

from .page_support import PAGE, fetch_of, listing
from .test_sources_support import make_engine, make_settings

SLUGS = ("first", "second", "third", "fourth")


@pytest.fixture
def session(tmp_path):
    """A session on a fresh database."""
    with Session(make_engine(tmp_path)) as opened:
        yield opened


def test_state_is_stored_and_read_back(session):
    save_state(session, 7, PageState(depth=2, seen=("a", "b"), empty_runs=1, first_done=True))
    assert load_state(session, 7) == PageState(depth=2, seen=("a", "b"), empty_runs=1, first_done=True)
    assert load_state(session, 8) is None


def test_state_keeps_only_the_newest_addresses(session):
    many = tuple(f"https://example.org/{n}" for n in range(SEEN_LIMIT + 5))
    save_state(session, 1, PageState(depth=1, seen=many))
    kept = load_state(session, 1).seen
    assert len(kept) == SEEN_LIMIT
    assert kept[-1] == many[-1] and kept[0] == many[5]


def test_a_document_that_cannot_be_read_counts_as_missing(session):
    session.add(RadarDoc(key=state_key(3), body='{"depth": "deep", "seen": 5}'))
    session.add(RadarDoc(key=state_key(4), body="not json"))
    session.commit()
    assert load_state(session, 3) is None
    assert load_state(session, 4) is None


def test_delete_state_removes_the_document_and_tolerates_none(session):
    save_state(session, 2, PageState(depth=1))
    delete_state(session, 2)
    delete_state(session, 2)
    assert load_state(session, 2) is None


def test_adding_a_page_stores_a_row_with_its_pattern(session):
    feed = add_page_source(session, PAGE, fetch=fetch_of({PAGE: listing(*SLUGS)}))
    assert (feed.kind, feed.feed_url, feed.name) == (PAGE_KIND, PAGE, "Example Research")
    assert feed.enabled is True and feed.name_overridden is False and feed.added_via == "manual"
    assert is_page(feed)
    assert load_state(session, feed.id) == PageState(depth=1)


def test_the_stored_address_is_the_one_the_site_answered_at(session):
    def fetch(url: str) -> FetchOutcome:
        return FetchOutcome(html=listing(*SLUGS), final_url=PAGE + "/?utm_source=x", reason_code=None)

    feed = add_page_source(session, "https://example.org/research", fetch=fetch)
    # The closing slash stays: some sites answer only at the address with it.
    assert feed.feed_url == PAGE + "/"
    again = add_page_source(session, PAGE, fetch=fetch_of({PAGE: listing(*SLUGS)}))
    assert again.id == feed.id


def test_a_name_the_reader_gives_is_kept(session):
    feed = add_page_source(session, PAGE, name="  My research page ", fetch=fetch_of({PAGE: listing(*SLUGS)}))
    assert feed.name == "My research page" and feed.name_overridden is True


def test_a_page_without_a_title_is_named_after_its_site(session):
    feed = add_page_source(session, PAGE, fetch=fetch_of({PAGE: listing(*SLUGS, title="")}))
    assert feed.name == "www.example.org"


def test_a_page_is_named_after_its_window_title_before_its_shared_title(session):
    # The shared title of a listing page is often one word ("Research"); the window title names the site too.
    html = listing(*SLUGS, title="Research | Example Lab").replace(
        "<head>", '<head><meta property="og:title" content="Research"/>')
    feed = add_page_source(session, PAGE, fetch=fetch_of({PAGE: html}))
    assert feed.name == "Research | Example Lab"


def test_adding_the_same_page_twice_keeps_one_row_and_its_seen_list(session):
    fetch = fetch_of({PAGE: listing(*SLUGS)})
    first = add_page_source(session, PAGE, fetch=fetch)
    save_state(session, first.id, PageState(depth=1, seen=("x",), first_done=True))
    again = add_page_source(session, PAGE, name="Other name", fetch=fetch)
    assert again.id == first.id and again.name == "Example Research"
    assert load_state(session, first.id).seen == ("x",)


def test_a_new_page_never_inherits_a_document_left_under_its_number(session):
    # A removed source's document may be left behind, and the database reuses the number.
    save_state(session, 1, PageState(depth=3, seen=("old",), empty_runs=1, first_done=True))
    feed = add_page_source(session, PAGE, fetch=fetch_of({PAGE: listing(*SLUGS)}))
    assert feed.id == 1
    assert load_state(session, 1) == PageState(depth=1)


def test_a_page_that_lists_too_few_articles_is_refused_and_nothing_is_stored(session):
    with pytest.raises(NotAFeedError) as refused:
        add_page_source(session, PAGE, fetch=fetch_of({PAGE: listing("first", "second")}))
    assert refused.value.kind == "not_a_page"
    assert "list of articles" in refused.value.reason
    assert session.exec(select(Feed)).all() == []


def test_a_refused_download_says_why(session):
    with pytest.raises(NotAFeedError) as refused:
        add_page_source(session, PAGE, fetch=fetch_of({}))
    assert refused.value.kind == "blocked"
    assert refused.value.reason.endswith(".")


def test_an_address_that_is_not_on_the_web_is_refused_before_any_request(session):
    calls: list[str] = []
    for bad in ("file:///C:/notes.html", "C:\\notes.html", "ftp://example.org/list", ""):
        with pytest.raises(NotAFeedError) as refused:
            add_page_source(session, bad, fetch=fetch_of({}, calls))
        assert refused.value.kind == "local_file"
    assert calls == []


def test_check_page_counts_the_articles_the_stored_pattern_picks(session):
    feed = add_page_source(session, PAGE, fetch=fetch_of({PAGE: listing(*SLUGS)}))
    answer = check_page(session, feed, fetch=fetch_of({PAGE: listing(*SLUGS, "fifth")}))
    assert answer == {"works": True, "items": 5, "newest": None, "title": "Example Research", "reason": None,
                      "code": None}


def test_check_page_says_when_the_page_no_longer_lists_articles(session):
    feed = add_page_source(session, PAGE, fetch=fetch_of({PAGE: listing(*SLUGS)}))
    answer = check_page(session, feed, fetch=fetch_of({PAGE: listing()}))
    assert answer["works"] is False and answer["items"] == 0
    assert "no longer lists articles" in answer["reason"]


def test_check_page_says_why_a_download_failed(session):
    feed = add_page_source(session, PAGE, fetch=fetch_of({PAGE: listing(*SLUGS)}))
    answer = check_page(session, feed, fetch=fetch_of({}))
    assert answer["works"] is False
    assert answer["reason"]


def test_removing_a_page_the_way_an_assistant_does_removes_what_it_remembered(tmp_path):
    from spyglass_service.feed_removal import remove_feed_with_items

    engine = make_engine(tmp_path)
    with Session(engine) as opened:
        feed_id = add_page_source(opened, PAGE, fetch=fetch_of({PAGE: listing(*SLUGS)})).id
    assert remove_feed_with_items(engine, make_settings(data_dir=tmp_path), feed_id) == 0
    with Session(engine) as opened:
        assert load_state(opened, feed_id) is None
        assert opened.exec(select(Feed)).all() == []
