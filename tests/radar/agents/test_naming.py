"""The checks behind the outside-text rules: removals, whole-word names, hosts and the page description."""

from spyglass_service.radar.agents.addresses import host_allowed, hosts_named
from spyglass_service.radar.agents.naming import (
    description_has_outside,
    is_removal,
    said_has,
    said_texts,
)


def test_removals_are_known_by_name_and_by_their_words():
    assert is_removal("sources_remove_feed") and is_removal("watch_unfollow_subject")
    assert is_removal("profile_remove_topic") and is_removal("some_future_delete_thing")
    assert not is_removal("sources_add_feed") and not is_removal("watch_set_paused")


def test_a_name_must_match_whole_words():
    said = said_texts(["Please start the brief earlier."])
    assert not said_has(said, "art")
    assert not said_has(said, "star")


def test_a_short_name_never_counts():
    said = said_texts(["Follow AI and ML news."])
    assert not said_has(said, "AI") and not said_has(said, "ML")


def test_a_name_matches_without_regard_to_case_but_with_its_punctuation():
    said = said_texts(["Remove the BBC feed.", "Add solid-state batteries, please."])
    assert said_has(said, "BBC")
    assert said_has(said, "Solid-State Batteries")
    assert not said_has(said, "solid state batteries")
    assert not said_has(said, "") and not said_has(said, None)


def test_the_whole_value_must_appear_symbols_included():
    said = said_texts(["Follow Umicore please."])
    assert said_has(said, "Umicore")
    assert not said_has(said, "Umicore -.-. .... .-")
    assert not said_has(said, "a") and not said_has(said, "Um")


def test_a_name_split_across_two_messages_does_not_match():
    said = said_texts(["I like Battery", "News a lot."])
    assert not said_has(said, "Battery News")
    assert said_has(said_texts(["I like Battery News a lot."]), "Battery News")


def test_a_host_counts_only_as_a_whole_token():
    named = hosts_named(["See https://www.news.example/path and fakenews.example and "
                         "news.example.evil.example"])
    assert host_allowed("https://news.example/rss", named)
    assert host_allowed("https://fakenews.example/rss", named)
    assert not host_allowed("https://evil.example/", named)
    assert not host_allowed("https://example/", named)
    assert "news.example.evil.example" in named and "evil.example" not in named


def test_the_description_holds_outside_names_when_a_feed_or_a_watch_entry_exists():
    assert not description_has_outside("sources_list", {"feeds": [], "can_add": [{"name": "x"}]})
    assert description_has_outside("sources_list", {"feeds": [{"name": "A feed"}]})
    assert not description_has_outside("watch_list", {"names": [], "suggested": [], "subjects": []})
    assert description_has_outside("watch_list", {"names": [], "suggested": [], "subjects": [{}]})
    assert description_has_outside("status_read", {"failing": [{"reason": "Server said no"}]})
    assert not description_has_outside("status_read", {"failing": [], "ready": True})
