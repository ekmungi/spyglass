"""The retired session passes stay retired: no tool, and no skill text that names one.

A Claude session once ran three bulk passes over the collected items (daily curation, relevance
filter, category review). Their results appear on no page, so the passes and their tools were
removed. These tests fail when one of the tools comes back, or when a skill still sends a session
to something that no longer exists.
"""

import re
from pathlib import Path

import pytest
from fastmcp import Client

from spyglass_service.config import Settings
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.mcp_server import ServiceState, build_mcp

REPO = Path(__file__).parents[1]
SKILLS = sorted((REPO / "skills").glob("*/SKILL.md"))

RETIRED_TOOLS = (
    "get_pending_items", "save_cards", "organize", "get_groups", "set_relevance",
    "get_categories", "categorize", "get_review_queue", "review_count", "confirm_categories",
    "get_brief",
)
# These two names are also plain English words, so in skill text only a tool reference counts:
# the name in backticks, or the name followed by an opening bracket.
PLAIN_WORDS = {"organize", "categorize"}
# Parts of the old page that a skill must not send a session to.
RETIRED_PHRASES = ("Work on the selection", "Inbox tab", "Review category queue", "Relevance pass",
                   "Categorize / review items", "daily curation", "relevance filter", "Inbox list")
# What the skill of a session must name instead: the brief of the Today page, and its button.
BRIEF_SKILL_NAMES = ("radar_today", "radar_get_item", "is_todays_brief", "brief_day", "Two numbers",
                     "use that number with those tools", "Make today's brief", "Compose now",
                     "update spyglass", "run my briefing")


def names_tool(text: str, tool: str) -> bool:
    """Whether `text` refers to the tool `tool`."""
    if tool in PLAIN_WORDS:
        return re.search(rf"`{tool}`|`{tool}\(|\b{tool}\(", text) is not None
    return re.search(rf"\b{tool}\b", text) is not None


@pytest.fixture
def state(tmp_path: Path) -> ServiceState:
    """The service state over an empty temporary database."""
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", vault_path=tmp_path)
    engine = create_db_engine(settings.db_path)
    init_db(engine)
    return ServiceState(settings=settings, engine=engine)


async def test_the_tool_server_offers_no_retired_tool(state: ServiceState) -> None:
    async with Client(build_mcp(state)) as client:
        names = {tool.name for tool in await client.list_tools()}
    assert not names & set(RETIRED_TOOLS)


async def test_no_tool_description_names_a_retired_tool(state: ServiceState) -> None:
    """A description that points at a removed tool sends a session to a call that fails."""
    async with Client(build_mcp(state)) as client:
        tools = await client.list_tools()
    named = {(tool.name, retired) for tool in tools for retired in RETIRED_TOOLS
             if names_tool(tool.description or "", retired)}
    assert not named


def test_the_skills_are_found() -> None:
    """Guards the two tests below against passing because no skill file was read."""
    assert {path.parent.name for path in SKILLS} >= {"spyglass", "spyglass-inbox"}


@pytest.mark.parametrize("skill", SKILLS, ids=lambda path: path.parent.name)
def test_no_skill_names_a_retired_tool(skill: Path) -> None:
    text = skill.read_text(encoding="utf-8")
    assert [tool for tool in RETIRED_TOOLS if names_tool(text, tool)] == []


@pytest.mark.parametrize("skill", SKILLS, ids=lambda path: path.parent.name)
def test_no_skill_names_a_retired_part_of_the_page(skill: Path) -> None:
    text = skill.read_text(encoding="utf-8")
    assert [phrase for phrase in RETIRED_PHRASES if phrase.lower() in text.lower()] == []


def test_the_skill_sends_a_session_to_the_brief_of_the_today_page() -> None:
    text = (REPO / "skills" / "spyglass" / "SKILL.md").read_text(encoding="utf-8")
    assert [name for name in BRIEF_SKILL_NAMES if name not in text] == []


def test_a_plain_word_counts_only_as_a_tool_reference() -> None:
    assert not names_tool("Archive the items you do not want to organize by hand.", "organize")
    assert names_tool("Call `organize` first.", "organize")
    assert names_tool("then categorize([{card_id, category}])", "categorize")
    assert names_tool("Call get_brief for the text.", "get_brief")
    assert not names_tool("Call get_briefing for the text.", "get_brief")
