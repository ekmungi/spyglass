"""The checks behind the outside-text rules: removals, plain addresses, names and the page description."""

import pytest

from spyglass_service.radar.agents.naming import (
    description_has_outside,
    is_removal,
    normal_words,
    plain_address,
    said_has,
)


def test_removals_are_known_by_name_and_by_their_words():
    assert is_removal("sources_remove_feed") and is_removal("watch_unfollow_subject")
    assert is_removal("profile_remove_topic") and is_removal("some_future_delete_thing")
    assert not is_removal("sources_add_feed") and not is_removal("watch_set_paused")


@pytest.mark.parametrize("address", ["https://unnamed.example/rss", "unnamed.example/feed.xml",
                                     "http://unnamed.example/"])
def test_plain_addresses(address):
    assert plain_address(address)


@pytest.mark.parametrize("address", [
    "https://unnamed.example/rss?d=secret", "https://unnamed.example/rss#d=secret",
    "https://user:pw@unnamed.example/rss", "https://unnamed.example/" + "p" * 101,
    "ftp://unnamed.example/rss", "https://unnamed.example/rss?"])
def test_addresses_that_are_not_plain(address):
    assert not plain_address(address)


def test_a_name_is_found_in_the_readers_words_without_regard_to_case_or_spacing():
    said = normal_words("Please   PAUSE umicore\nand add  Battery News.")
    assert said_has(said, "Umicore") and said_has(said, "battery news")
    assert not said_has(said, "Acme") and not said_has(said, "") and not said_has(said, None)


def test_the_description_holds_outside_names_when_a_feed_or_a_watch_entry_exists():
    assert not description_has_outside("sources_list", {"feeds": [], "can_add": [{"name": "x"}]})
    assert description_has_outside("sources_list", {"feeds": [{"name": "A feed"}]})
    assert not description_has_outside("watch_list", {"names": [], "suggested": [], "subjects": []})
    assert description_has_outside("watch_list", {"names": [], "suggested": [], "subjects": [{}]})
    assert description_has_outside("status_read", {"failing": [{"reason": "Server said no"}]})
    assert not description_has_outside("status_read", {"failing": [], "ready": True})
