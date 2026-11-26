"""Finding addresses in an action's inputs and hosts in the reader's words, for the rule after reading."""

import pytest

from spyglass_service.radar.agents.addresses import (
    address_problem,
    addresses_in,
    host_allowed,
    host_of,
    hosts_named,
    shown_address,
)


def test_addresses_are_found_by_key_and_by_scheme_at_any_depth():
    args = {"url": "example.org/feed", "note": "see https://other.example/a?b=1 now",
            "nested": [{"website": "https://www.site.example/"}], "name": "Plain words"}
    found = addresses_in(args)
    assert "example.org/feed" in found
    assert "https://other.example/a?b=1" in found
    assert "https://www.site.example/" in found
    assert len(found) == 3


def test_no_address_in_plain_inputs():
    assert addresses_in({"name": "Robotics", "section": "health"}) == []


def test_host_of_normalises_case_scheme_and_www():
    assert host_of("HTTPS://WWW.Example.ORG/feed") == "example.org"
    assert host_of("example.org/feed") == "example.org"
    assert host_of("https://other.example./x") == "other.example"
    assert host_of("not an address") is None


def test_hosts_named_in_the_readers_words():
    named = hosts_named(["Please look at other.example and https://www.news.example/path",
                         "my mail is me@mail.example", "nothing here"])
    assert {"other.example", "news.example", "mail.example"} <= named


def test_host_allowed_only_for_a_named_host():
    named = frozenset({"other.example"})
    assert host_allowed("https://other.example/?d=secret", named)
    assert host_allowed("https://www.other.example/feed", named)
    assert not host_allowed("https://attacker.example/x?d=secret", named)
    assert not host_allowed("https://other.example.attacker.example/", named)


@pytest.mark.parametrize("address", [
    "http://127.0.0.1/x", "https://user:pw@example.org/feed", "file:///etc/passwd",
    "https://example.org/" + "a" * 500, "http://localhost:7777/api", "https://[::1/"])
def test_address_problem_for_private_credentialed_long_or_odd_addresses(address):
    assert address_problem(address)


def test_an_address_the_guard_cannot_check_is_refused(monkeypatch):
    def broken(url, resolver=None):
        raise UnicodeError("label too long")

    monkeypatch.setattr("spyglass_service.radar.netguard.is_public_url", broken)
    assert address_problem("https://" + "x" * 70 + ".example/")


def test_address_problem_none_for_a_public_address():
    assert address_problem("https://example.org/feed.xml") is None


def test_shown_address_is_host_and_path_cut_to_eighty():
    assert shown_address(["https://www.example.org/feed.xml?token=abc"]) == "www.example.org/feed.xml"
    long = shown_address(["https://example.org/" + "p" * 200])
    assert len(long) <= 80 and long.startswith("example.org/ppp")
