"""The marked block a page agent uses to ask for actions or to offer a proposal, and how it is read."""

import json

from spyglass_service.radar.agents.protocol import (
    MAX_CALLS,
    MAX_ITEMS,
    BlockFilter,
    parse_reply,
)


def block(payload) -> str:
    """One marked block holding `payload` as JSON (or as given text)."""
    body = payload if isinstance(payload, str) else json.dumps(payload)
    return f"```spyglass-action\n{body}\n```"


def test_plain_text_has_no_calls_and_no_error():
    parsed = parse_reply("Here is what your profile says.")
    assert parsed.text == "Here is what your profile says."
    assert parsed.calls == [] and parsed.proposal is None and parsed.error is None


def test_one_block_with_two_calls():
    reply = block({"actions": [{"name": "profile_read", "args": {}},
                               {"name": "profile_add_topic", "args": {"name": "Robotics"}}]})
    parsed = parse_reply(reply)
    assert parsed.error is None
    assert [(c.name, c.args) for c in parsed.calls] == [
        ("profile_read", {}), ("profile_add_topic", {"name": "Robotics"})]
    assert parsed.text == ""


def test_a_call_without_args_gets_empty_args():
    parsed = parse_reply(block({"actions": [{"name": "sources_list"}]}))
    assert parsed.calls[0].args == {}


def test_a_proposal_is_read_with_its_items():
    proposal = {"intro": "Pick what you want.", "button": "Add to my sources",
                "groups": [{"label": "Feeds", "items": [
                    {"label": "Example News", "selected": True, "action": "sources_add_feed",
                     "args": {"url": "https://example.org/feed.xml"}},
                    {"label": "Other News", "selected": False, "action": "sources_add_feed",
                     "args": {"url": "https://other.example/rss"}}]}]}
    parsed = parse_reply(block({"proposal": proposal}))
    assert parsed.error is None and parsed.calls == []
    assert parsed.proposal.intro == "Pick what you want."
    assert parsed.proposal.button == "Add to my sources"
    items = parsed.proposal.groups[0].items
    assert [(i.label, i.selected, i.action) for i in items] == [
        ("Example News", True, "sources_add_feed"), ("Other News", False, "sources_add_feed")]
    assert items[0].args == {"url": "https://example.org/feed.xml"}


def test_text_around_a_block_is_kept_and_the_block_removed():
    reply = "I will test it.\n" + block({"actions": [{"name": "sources_list"}]}) + "\nThen I report."
    parsed = parse_reply(reply)
    assert parsed.error is None
    assert "spyglass-action" not in parsed.text and "sources_list" not in parsed.text
    assert parsed.text.startswith("I will test it.")
    assert parsed.text.endswith("Then I report.")


def test_broken_json_is_an_error_with_no_calls():
    parsed = parse_reply("Sure.\n" + block('{"actions": [{"name": "x"'))
    assert parsed.error and parsed.calls == [] and parsed.proposal is None
    assert parsed.text == "Sure."


def test_two_blocks_are_an_error_with_no_calls():
    one = block({"actions": [{"name": "sources_list"}]})
    parsed = parse_reply(one + "\n" + one)
    assert parsed.error and parsed.calls == []


def test_an_unknown_key_is_an_error():
    for payload in ({"actions": [], "extra": 1}, {"do": []},
                    {"actions": [{"name": "a", "args": {}, "why": "x"}]}):
        parsed = parse_reply(block(payload))
        assert parsed.error and parsed.calls == [], payload


def test_more_than_twenty_calls_is_an_error():
    calls = [{"name": "sources_list"} for _ in range(MAX_CALLS + 1)]
    parsed = parse_reply(block({"actions": calls}))
    assert parsed.error and parsed.calls == []
    assert parse_reply(block({"actions": calls[:MAX_CALLS]})).error is None


def test_more_than_sixty_items_is_an_error():
    item = {"label": "x", "selected": True, "action": "profile_add_topic", "args": {"name": "x"}}
    groups = [{"label": "A", "items": [item] * 40}, {"label": "B", "items": [item] * (MAX_ITEMS - 39)}]
    parsed = parse_reply(block({"proposal": {"intro": "i", "groups": groups, "button": "b"}}))
    assert parsed.error and parsed.proposal is None
    groups[1]["items"] = [item] * (MAX_ITEMS - 40)
    assert parse_reply(block({"proposal": {"intro": "i", "groups": groups, "button": "b"}})).error is None


def test_an_unclosed_block_is_an_error_and_hides_its_text():
    parsed = parse_reply("Working.\n```spyglass-action\n{\"actions\": []")
    assert parsed.error and parsed.calls == []
    assert parsed.text == "Working."


def test_other_code_fences_are_plain_text():
    reply = "Example:\n```python\nprint(1)\n```\nDone."
    parsed = parse_reply(reply)
    assert parsed.error is None and parsed.text == reply


def test_block_holding_a_list_is_an_error():
    assert parse_reply(block([1, 2])).error


def test_the_filter_streams_the_same_text_as_the_parser_in_any_chunking():
    reply = ("Before ``inline`` text.\n" + block({"actions": [{"name": "sources_list"}]})
             + "\nAfter `x`.\n```py\ncode\n```")
    expected = parse_reply(reply).text
    for size in (1, 2, 3, 5, 7, 11, 1000):
        stream = BlockFilter()
        shown = "".join(stream.feed(reply[i:i + size]) for i in range(0, len(reply), size))
        shown += stream.finish()
        assert shown.strip() == expected, size
        assert "sources_list" not in shown
