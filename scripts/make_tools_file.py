"""Write the list of the service's tools that the plugin shows before Spyglass runs.

Run from the repo root after changing a tool:

    uv run python scripts/make_tools_file.py

The plugin's tool server (`launch/helper.py`) answers a session at once, before the service runs
or is even installed, so it reads the list from `launch/tools.json`. A test compares that file
with the service's own list and names this script when the two differ.
"""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from sqlmodel import create_engine

from spyglass_service.config import Settings
from spyglass_service.launch.helper import TOOLS_FILE
from spyglass_service.mcp_server import ServiceState, build_mcp


async def service_tools(data_dir: Path) -> list[dict]:
    """Every tool of the service as the MCP protocol describes it, ordered by name.

    data_dir: any folder; building the server only registers the tools and reads no data.
    """
    settings = Settings(_env_file=None, data_dir=data_dir)
    engine = create_engine("sqlite://")
    try:
        tools = await build_mcp(ServiceState(settings=settings, engine=engine)).list_tools()
        described = [tool.to_mcp_tool().model_dump(mode="json", by_alias=True, exclude_none=True)
                     for tool in tools]
    finally:
        engine.dispose()
    # `_meta` holds notes of the server library, which mean nothing to a client.
    return sorted(({k: v for k, v in tool.items() if k != "_meta"} for tool in described),
                  key=lambda tool: tool["name"])


def as_text(tools: list[dict]) -> str:
    """The file's content: one tool per line, so that a change shows as a short difference."""
    lines = ",\n".join(json.dumps(tool, ensure_ascii=False, sort_keys=True) for tool in tools)
    return f"[\n{lines}\n]\n"


def main() -> None:
    """Write `launch/tools.json`."""
    with tempfile.TemporaryDirectory() as folder:
        tools = asyncio.run(service_tools(Path(folder)))
    TOOLS_FILE.write_text(as_text(tools), encoding="utf-8", newline="\n")
    print(f"{len(tools)} tools written to {TOOLS_FILE}")


if __name__ == "__main__":
    main()
