"""Deleting all data is done by hand only: no registry action and no tool of the tool server can do it.

A page agent and a Claude session reach Spyglass only through the registry actions (and the tool server
offers exactly those, plus a few older read tools), so the test looks at all three: the registry, the
tool list, and the code of the places they are made of.
"""

from pathlib import Path

import pytest
from fastmcp import Client

import spyglass_service.radar.actions  # noqa: F401 -- importing it registers every action
from spyglass_service.mcp_server import ServiceState, build_mcp
from spyglass_service.radar.actions import registry

from .test_assist_support import make_settings

SRC = Path(__file__).parents[2] / "src" / "spyglass_service"
# The only places that may name the reset: its own package and the one address that serves it.
WORDS = ("data_reset", "run_reset")


@pytest.fixture
def state(engine, tmp_path) -> ServiceState:
    """The tool server's state over a scratch database."""
    return ServiceState(settings=make_settings(tmp_path), engine=engine)


def test_no_registry_action_is_named_or_described_as_a_reset_of_all_data() -> None:
    for action in registry.all_actions():
        text = f"{action.name} {action.summary}".lower()
        assert "reset" not in text and "wipe" not in text and "delete all" not in text, action.name
        assert "everything" not in action.name and "danger" not in action.name, action.name


def test_no_registry_action_takes_a_scope_or_a_confirm_word_of_the_reset() -> None:
    for action in registry.all_actions():
        fields = set(action.input_model.model_fields)
        assert not {"scope", "confirm"} <= fields, action.name


async def test_no_tool_of_the_tool_server_resets(state) -> None:
    async with Client(build_mcp(state)) as client:
        tools = await client.list_tools()
    assert len(tools) > 20
    for tool in tools:
        text = f"{tool.name} {tool.description}".lower()
        assert "reset" not in text and "wipe" not in text and "delete all" not in text, tool.name
        assert not {"scope", "confirm"} <= set((tool.inputSchema or {}).get("properties", {})), tool.name


def test_no_action_or_tool_module_reaches_the_reset() -> None:
    folders = [SRC / "radar" / "actions", SRC / "radar" / "agents"]
    files = [p for folder in folders for p in folder.rglob("*.py")]
    files += [SRC / "mcp_server.py", SRC / "radar" / "mcp_actions.py", SRC / "radar" / "mcp_tools.py",
              SRC / "radar" / "mcp_filing.py", SRC / "radar" / "mcp_filing_tools.py"]
    assert len(files) > 20
    for path in files:
        text = path.read_text(encoding="utf-8")
        for word in WORDS:
            assert word not in text, f"{path.name} names {word}"


def test_the_two_resets_are_listed_as_done_by_hand_in_the_coverage_list() -> None:
    from spyglass_service.radar.actions.coverage import BY_HAND_REASONS, coverage

    rows = [row for row in coverage() if "Danger zone" in row.element]
    assert len(rows) == 1 and rows[0].page == "settings" and rows[0].action is None
    assert rows[0].by_hand in BY_HAND_REASONS and "only the reader" in rows[0].by_hand
