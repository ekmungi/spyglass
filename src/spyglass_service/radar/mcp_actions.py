"""The registry's actions as tools of the tool server, and the instruction texts it serves.

An outside AI program that does not know Spyglass can set it up and repair a failing source through
the same checked actions that Spyglass's own page agents use. One tool is registered for each action
of the registry, in a loop, so a new action needs no second edit. A call runs through `run_action`
for the actor "tool server" and without a conversation, so everything the registry checks (the
inputs, the limits, what is done by hand only) applies here too.

A result that can hold text from outside Spyglass (feed titles, names, web pages, files) comes back
inside the tool server's material fence (`mcp_fence`), with its notice. The tool that reads a web
page is marked as reaching the open web and not as read-only; removal tools are marked destructive.

An outside program has no conversation and so none of the page agents' limits on addresses. The
tools whose inputs hold an address (read a page, find, test and add a feed, send a link, and any
other such action) are therefore offered only while the reader's setting "outside programs may open
web addresses through Spyglass" is on: while it is off they are not listed, and a call to one
answers a sentence that says where to switch it on.
"""

import json
from typing import Any

import anyio
from fastmcp import FastMCP
from fastmcp.server.middleware import Middleware
from fastmcp.tools import Tool, ToolResult
from mcp.types import ToolAnnotations
from pydantic import ConfigDict, Field

import spyglass_service.radar.actions  # noqa: F401 -- importing it registers every action
from spyglass_service.radar.actions.registry import Action, ActionContext, all_actions, run_action
from spyglass_service.radar.agents.addresses import ADDRESS_KEYS
from spyglass_service.radar.agents.definitions import READING_TOOLS, returns_outside, whole_instruction
from spyglass_service.radar.agents.naming import is_removal
from spyglass_service.radar.mcp_fence import NOTICE, fence, material_text, one_line

# How the record of writes names this caller.
ACTOR = "tool server"
# The name under which the guide for outside AI programs is served.
GUIDE_NAME = "operate-spyglass"
# The instruction names `get_instructions` serves from the instruction files shipped with the app.
INSTRUCTION_FILES = {
    "page:profile": "profile.md",
    "page:sources": "sources.md",  # the Following page keeps its internal name "sources"
    "page:settings": "settings.md",
    GUIDE_NAME: "operator_guide.md",
}
# The tools whose work reaches the open web (a page, a feed, a news search, a model).
OPEN_WORLD = frozenset({"read_web_page", "sources_find_feed", "sources_test_feed", "sources_add_feed",
                        "sources_test_source", "sources_try_fixes", "sources_change_address",
                        "watch_follow_subject", "watch_propose_names"})
# Opening an address is not read-only for a client: the address it opens can carry data out.
NOT_READ_ONLY = frozenset({"read_web_page", "sources_test_feed", "sources_find_feed"})
# Writes that overwrite what was there (besides the removals, which are found by name): the text
# about the reader, an area's name or description, a source's areas or kind, and settings.
OVERWRITES = frozenset({"profile_set_statement", "profile_update_section", "sources_set_areas",
                        "sources_set_kind", "settings_set"})
# The most characters of one fenced result.
MAX_RESULT_CHARS = 60_000
# The longest error sentence passed on from an action whose results hold outside text.
MAX_ERROR_CHARS = 400
# The reader's setting that lets outside programs use the tools that open or store an address.
OPEN_ADDRESSES_SETTING = "outside_programs_may_open_addresses"
ADDRESSES_OFF = ("Outside programs may not open web addresses through Spyglass. The reader can allow "
                 "it in Spyglass's Settings with the setting \"Outside programs may open web addresses "
                 "through Spyglass\" (outside_programs_may_open_addresses).")


def address_actions() -> frozenset[str]:
    """Every action whose inputs can hold a web address (an input named url, website, link and so on)."""
    return frozenset(a.name for a in all_actions() if set(a.input_model.model_fields) & ADDRESS_KEYS)


def addresses_allowed(state: Any) -> bool:
    """Whether the reader lets outside programs open web addresses through Spyglass (off by default)."""
    return bool(getattr(getattr(state, "settings", None), OPEN_ADDRESSES_SETTING, False))


def fenced_body(action_name: str, ok: bool, result: Any, error: str | None) -> dict:
    """The answer of a tool whose action returns outside text: the result fenced, with the notice."""
    if not ok:
        return {"ok": False, "notice": NOTICE, "error": one_line(error, MAX_ERROR_CHARS)}
    text = json.dumps(result, ensure_ascii=False, default=str, indent=1)
    return {"ok": True, "notice": NOTICE,
            "result": fence(f'action="{action_name}"', material_text(text, MAX_RESULT_CHARS))}


class ActionTool(Tool):
    """The tool of one registry action; the tool's name, description and inputs are the action's own."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    action_name: str
    # The service state that supplies the engine and the settings; never part of the tool's schema.
    service_state: Any = Field(default=None, exclude=True)

    async def run(self, arguments: dict[str, Any]) -> ToolResult:
        """Run the action and answer `{"ok": true, "result": ...}` or `{"ok": false, "error": ...}`.

        A tool that opens or stores an address answers ADDRESSES_OFF, and runs nothing, while the
        reader's setting for it is off.
        """
        if self.action_name in address_actions() and not addresses_allowed(self.service_state):
            return ToolResult(structured_content={"ok": False, "refused": True, "error": ADDRESSES_OFF})
        outcome = await anyio.to_thread.run_sync(self._run_blocking, arguments)
        # The profile can hold text from a CV or a page, so it is fenced like outside text too.
        if (returns_outside(self.action_name) or self.action_name in READING_TOOLS
                or self.action_name == "profile_read"):
            body = fenced_body(self.action_name, outcome.ok, outcome.result, outcome.error)
            if outcome.refused:
                body["refused"] = True
            return ToolResult(structured_content=body)
        if outcome.ok:
            body: dict[str, Any] = {"ok": True, "result": outcome.result}
        else:
            body = {"ok": False, "error": outcome.error}
            if outcome.refused:
                body["refused"] = True
        return ToolResult(structured_content=body)

    def _run_blocking(self, arguments: dict[str, Any]):
        """The blocking part of a call: actions read the database, files and the network."""
        state = self.service_state
        ctx = ActionContext(state.engine, state.settings, _app_state(state), thread_id=None)
        return run_action(ctx, self.action_name, arguments, actor=ACTOR)


def _app_state(state: Any) -> Any:
    """What actions read from the application's state: the service state and the scheduler."""
    return getattr(state, "app_state", None) or _Fallback(state)


class _Fallback:
    """The application state when the tool server runs without the web application (tests)."""

    def __init__(self, service_state: Any) -> None:
        """Keep the service state, which is what actions look up first."""
        self.service_state = service_state


def _tool_for(action: Action, state: Any) -> ActionTool:
    """The tool that offers one action."""
    return ActionTool(
        name=action.name, description=action.summary,
        parameters=action.input_model.model_json_schema(),
        annotations=ToolAnnotations(
            readOnlyHint=not action.writes and action.name not in NOT_READ_ONLY,
            destructiveHint=action.writes and (is_removal(action.name) or action.name in OVERWRITES),
            openWorldHint=action.name in OPEN_WORLD),
        action_name=action.name, service_state=state)


class AddressToolGate(Middleware):
    """Leaves the tools that open or store an address out of the tool list while the setting is off."""

    def __init__(self, state: Any, names: frozenset[str]) -> None:
        """Keep the service state (whose settings hold the switch) and the names of those tools."""
        self.state, self.names = state, names

    async def on_list_tools(self, context, call_next):
        """The tool list, without the address tools unless the reader allows them."""
        tools = await call_next(context)
        if addresses_allowed(self.state):
            return tools
        return [tool for tool in tools if tool.name not in self.names]


def _taken_names(mcp: FastMCP) -> set[str]:
    """The names of the tools already on `mcp` (read from its local provider's table)."""
    components = getattr(mcp.local_provider, "_components", {})
    return {key.removeprefix("tool:").split("@", 1)[0] for key in components if key.startswith("tool:")}


def register_action_tools(mcp: FastMCP, state: Any) -> None:
    """Add one tool for each registry action, and the gate that hides the address tools while the
    reader's setting for them is off.

    Raises ValueError when an action's name is already a tool: renaming either would break callers, so
    the clash is reported at start-up instead of one tool silently replacing the other.
    """
    taken = _taken_names(mcp)
    for action in all_actions():
        if action.name in taken:
            raise ValueError(f"The action {action.name!r} has the name of an existing tool.")
        mcp.add_tool(_tool_for(action, state))
    mcp.add_middleware(AddressToolGate(state, address_actions()))


def guide_answer(job: str) -> dict | None:
    """The answer of `get_instructions` for one of the served instruction names, or None for any other."""
    file_name = INSTRUCTION_FILES.get(job)
    if file_name is None:
        return None
    try:
        text = whole_instruction(file_name)
    except FileNotFoundError:
        return {"job": job, "error": "not_available", "detail": "These instructions are not available yet."}
    return {"job": job, "instructions": text}
