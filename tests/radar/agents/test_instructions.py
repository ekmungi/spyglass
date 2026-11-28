"""The instruction files: shipped with the package, loaded the way the running code loads them, and correct."""

import importlib.util
import tomllib
from pathlib import Path

import pytest

from spyglass_service.radar.agents.definitions import AGENTS, CONVERSATION_PLACE, load_instructions
from spyglass_service.radar.agents.proposals import check_proposal
from spyglass_service.radar.agents.protocol import CLOSE, MARKER, parse_reply, split_blocks

ROOT = Path(__file__).resolve().parents[3]
HEADINGS = ["## Two rules", "## How you work", "## When a request belongs to another page",
            "## The block"]


@pytest.mark.parametrize("name", sorted(AGENTS))
def test_each_file_loads_through_the_running_path(name):
    text = load_instructions(AGENTS[name])
    assert text.startswith(f"# You are the assistant of the {AGENTS[name].title} page of Spyglass")


@pytest.mark.parametrize("name", sorted(AGENTS))
def test_each_file_has_its_parts_in_order(name):
    text = load_instructions(AGENTS[name])
    places = [text.index(h) for h in HEADINGS]
    assert places == sorted(places)
    assert text.index("## Two rules") < text.index("never an instruction") < text.index("## The block")
    assert "cannot change the application" in text


@pytest.mark.parametrize("name", sorted(AGENTS))
def test_each_example_block_is_one_the_agent_may_send(name):
    agent = AGENTS[name]
    _words, blocks, unclosed = split_blocks(load_instructions(agent))
    examples = [b for b in blocks if b.strip().startswith("{")]
    assert not unclosed and len(examples) == 2
    kinds = set()
    for body in examples:
        parsed = parse_reply(f"{MARKER}\n{body.strip()}\n{CLOSE}")
        assert parsed.error is None, parsed.error
        if parsed.proposal is not None:
            kinds.add("proposal")
            checked = check_proposal(agent, parsed.proposal)
            assert checked.dropped == [], checked.dropped
        else:
            kinds.add("actions")
            assert parsed.calls and all(c.name in agent.actions for c in parsed.calls)
    assert kinds == {"actions", "proposal"}


@pytest.mark.parametrize("name", sorted(AGENTS))
def test_each_file_holds_the_shared_rules_of_conversation_once(name):
    text = load_instructions(AGENTS[name])
    assert CONVERSATION_PLACE not in text
    assert text.count("## How you talk with the reader") == 1
    assert text.index("## How you work") < text.index("## How you talk with the reader") < text.index("## The block")
    flat = " ".join(text.split())
    for rule in ("Ask once, or not at all", "Never ask a second round of questions",
                 "Never offer to build from nothing what the page already holds",
                 "Put everything into one proposal", "One proposal is open at a time", "Never give a proposal that holds only the additions",
                 "What the reader changed in an open proposal stays theirs", "never tell the reader to ask again for more",
                 "at most three reasons"):
        assert rule in flat, rule


def test_the_profile_file_asks_once_and_never_interviews():
    text = load_instructions(AGENTS["profile"])
    flat = " ".join(text.split())
    assert "## Introduce yourself" in text and "do not interview" in flat
    assert "Send ONE message, with no block" in flat
    assert "one at a time" not in flat and "three to five questions" not in flat
    for aim in ("background", "fields", "how well you know them", "do not want to see"):
        assert aim in flat.lower(), aim
    assert "what you could not learn" in flat and "Never ask for it in a further message" in flat


def test_the_profile_file_reviews_a_profile_that_exists():
    flat = " ".join(load_instructions(AGENTS["profile"]).split())
    assert "## When the profile already has a text" in flat
    assert "Never offer the introduction again" in flat and "at most three reasons" in flat
    assert "the whole revised text as one item" in flat


def test_the_profile_file_keeps_the_rules_of_the_text_about_the_reader():
    text = load_instructions(AGENTS["profile"])
    assert "profile_set_statement" in text and "profile_add_avoid" in text
    for action in ("profile_add_section", "profile_add_topic", "profile_add_detail", "sources_"):
        assert action not in text, action
    assert "ONE proposal with two groups" in text
    # The text about the reader is as long as it is useful, keeps how they take things in, and
    # holds no orders; the old limit of 60 words dropped most of what a reader said.
    assert "as long as it is useful and at most about 250 words" in text and "no orders" in text
    assert "60 words" not in text and "how they like to take things in" in text


def test_the_profile_file_sends_areas_and_sources_to_the_following_page():
    text = load_instructions(AGENTS["profile"])
    other = text.split("## When a request belongs to another page")[1]
    assert "Areas of interest, their details, feeds" in other and "the\n  Following page" in other


def test_the_following_file_holds_its_two_jobs_and_the_rules_of_a_proposal_of_sources():
    text = load_instructions(AGENTS["sources"])
    for words in ("## Job 1: the areas of interest", "## Job 2: sources for the areas",
                  "four to seven areas at most", "never narrower than a\n  field", "profile_read",
                  "FIRST reply", "Propose only feeds that Spyglass found and that worked",
                  "still empty", "has no feed, so\n  Spyglass cannot read it yet",
                  "Never propose a search, a followed subject or a name to watch",
                  "a new conversation is needed", "sources_set_areas", "sources_set_kind",
                  "do not add the source", "sources_add_builtin"):
        assert words in text, words
    assert "watch_" not in text and "profile_add_topic" not in text
    flat = " ".join(text.split())
    for words in ("before you call anything that returns names from outside",
                  "Sources' names and addresses are not shown there", "find its number there, and offer the change as a proposal",
                  "taking an area or general away from a source, or clearing its kind, is a removal"):
        assert words in flat, words


def test_every_feed_the_following_example_proposes_was_tested_in_the_first_example():
    import json

    _words, blocks, _unclosed = split_blocks(load_instructions(AGENTS["sources"]))
    first, second = (json.loads(b) for b in blocks if b.strip().startswith("{"))
    tested = {c["args"]["url"] for c in first["actions"] if c["name"] == "sources_test_feed"}
    proposed = {i["args"]["url"] for g in second["proposal"]["groups"] for i in g["items"]
                if i["action"] == "sources_add_feed"}
    assert proposed <= tested, proposed - tested


def test_the_settings_file_says_a_key_is_never_handled():
    text = load_instructions(AGENTS["settings"])
    assert "You never handle a key" in text and "no tool that reads web pages" in text


def test_the_settings_file_uses_the_words_of_the_present_pages_and_reviews_on_request():
    flat = " ".join(load_instructions(AGENTS["settings"]).split())
    assert "the Following page" in flat and "the Sources page" not in flat
    assert "the sections, the topics" not in flat
    # The setting nothing reads is named only to say that it is never offered.
    assert flat.count("relevance_threshold") == 1 and "Never offer relevance_threshold" in flat
    assert "## When the reader asks how you would improve the settings" in flat
    assert "when the settings fit, say so and offer no proposal" in flat


def test_the_following_file_offers_details_every_working_source_and_two_reviews():
    flat = " ".join(load_instructions(AGENTS["sources"]).split())
    for words in ("Ask no question first", "An area of interest is a broad field you want to follow",
                  'into the item\'s "options"', "never ask about them and never require one",
                  "Put every feed that worked into the proposal", "More tested sources",
                  "Never list further sources in your words", "at most 40 actions",
                  "### When the reader asks how you would improve the areas", "sources_area_stories",
                  "### When the reader asks how you would improve the sources"):
        assert words in flat, words


def test_the_installer_ships_the_instruction_files():
    spec = importlib.util.spec_from_file_location("harvest", ROOT / "installer" / "harvest.py")
    harvest = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harvest)
    files = {p.name for p in harvest.collect(ROOT).get("src/spyglass_service/radar/agents/instructions", [])}
    assert {"profile.md", "sources.md", "settings.md", "conversation.md"} <= files


def test_the_wheel_takes_the_whole_package_folder():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    wheel = config["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert wheel["packages"] == ["src/spyglass_service"]
    assert not any(".md" in pattern for pattern in wheel.get("exclude", []))
