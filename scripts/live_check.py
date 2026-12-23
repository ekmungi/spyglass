"""Install, start, use and stop Spyglass the way a session does, in a folder of its own.

It starts the tool server with the very commands in the plugin files of Claude Code and Codex and
talks to it as they do. Nothing of the real Spyglass is touched: home folder, data, program and port
are the check's own. It opens no browser and follows no source. The first run downloads the packages.

    uv run --no-project --python 3.12 scripts/live_check.py [--home FOLDER] [--port 7797]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# How long the first installation may take; a fast connection needs one to two minutes.
INSTALL_LIMIT_S = 900
# A tool that only reads, so the check changes nothing.
READING_TOOL = "status_read"


class Session:
    """One session of Claude Code or Codex: its tool server, spoken to line by line."""

    def __init__(self, server: dict, home: Path) -> None:
        """server: the entry in the plugin file. home: Spyglass's home folder for this check."""
        args = [arg.replace("${CLAUDE_PLUGIN_ROOT}", str(ROOT)) for arg in server["args"]]
        folder = ROOT / server["cwd"] if "cwd" in server else home
        self._process = subprocess.Popen(  # noqa: S603 -- the plugin's own command
            [shutil.which(server["command"]), *args], cwd=folder, text=True, encoding="utf-8",
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, env={**os.environ, "SPYGLASS_HOME": str(home)})
        self._last = 0
        self.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "live-check", "version": "1"}})

    def ask(self, method: str, params: dict | None = None) -> dict:
        """Send one request and return its result."""
        self._last += 1
        self._process.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "id": self._last, "method": method, "params": params or {}}) + "\n")
        self._process.stdin.flush()
        answer = json.loads(self._process.stdout.readline())
        if answer.get("id") != self._last or "result" not in answer:
            raise AssertionError(f"{method} failed: {answer}")
        return answer["result"]

    def use(self, tool: str) -> tuple[bool, str]:
        """Call a tool without arguments; whether it worked, and what it said."""
        result = self.ask("tools/call", {"name": tool, "arguments": {}})
        return not result.get("isError"), result["content"][0]["text"]

    def end(self) -> None:
        """End the session as Claude Code does on Windows: the server and everything below it."""
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self._process.pid)],  # noqa: S603, S607
                           capture_output=True, check=False)
        else:
            self._process.kill()
        self._process.wait(timeout=20)


def check(ok: bool, what: str) -> None:
    """Report one step, and stop the check when it failed."""
    print(f"{'ok  ' if ok else 'FAIL'} {what}", flush=True)
    if not ok:
        raise SystemExit(1)


def page(port: int, path: str) -> str:
    """What the running Spyglass answers at `path`."""
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=20) as answer:  # noqa: S310
        return answer.read().decode("utf-8")


def wait_for_page(session: Session, started: float) -> None:
    """Ask for the status as a session would, until Spyglass runs."""
    said = ""
    while time.monotonic() - started < INSTALL_LIMIT_S:
        worked, said = session.use("spyglass_status")
        if "is running at" in said:
            return
        if not worked:
            break
        time.sleep(3)
    check(False, f"Spyglass runs after its installation ({said})")


def run(home: Path, port: int) -> None:
    """The whole check, in the order a reader would meet it."""
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.json").write_text(json.dumps({"data_dir": str(home / "data"), "port": port}), encoding="utf-8")
    (home / "data").mkdir(exist_ok=True)
    claude = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["mcpServers"]["spyglass"]
    codex = json.loads((ROOT / "codex.mcp.json").read_text(encoding="utf-8"))["mcpServers"]["spyglass"]

    started = time.monotonic()
    first = Session(claude, home)
    check(True, f"the tool server of Claude Code's plugin answers after {time.monotonic() - started:.1f} s")
    names = {tool["name"] for tool in first.ask("tools/list")["tools"]}
    check({"open_spyglass", "spyglass_status", "stop_spyglass", READING_TOOL} <= names, f"it offers {len(names)} tools")
    check("not running" in first.use("spyglass_status")[1], "asking for the status starts nothing")

    started = time.monotonic()
    _, said = first.use(READING_TOOL)
    print(f"     a tool of a closed Spyglass says: {said[:110]}", flush=True)
    wait_for_page(first, started)
    check(True, f"Spyglass runs {time.monotonic() - started:.0f} s after the first use of a tool")
    worked, said = first.use(READING_TOOL)
    check(worked, f"the tool is passed on to it: {said[:90]!r}")

    first.end()
    time.sleep(3)
    check('<div id="root">' in page(port, "/"), "the page still answers after the session has ended")
    check("<svg" in page(port, "/favicon.svg"), "the page has its icon")
    check("mode" in json.loads(page(port, "/api/radar/look")), "the page can ask for the common look")

    second = Session(codex, home)
    check(second.use(READING_TOOL)[0], "a session of Codex's plugin uses the running Spyglass")
    worked, said = second.use("stop_spyglass")
    check(worked and "has stopped" in said, "it stops in the orderly way")
    started = time.monotonic()
    second.use(READING_TOOL)
    wait_for_page(second, started)
    check(True, f"it starts again in {time.monotonic() - started:.1f} s")
    check(second.use("stop_spyglass")[0], "and stops again")
    second.end()


def main() -> int:
    """Read the command line and run the check in its own folder."""
    parser = argparse.ArgumentParser(description="Install, start, use and stop the plugin")
    parser.add_argument("--home", type=Path, help="where to install (default: a new temporary folder)")
    parser.add_argument("--port", type=int, default=7797)
    args = parser.parse_args()
    # Output sent to a file has the system's own encoding on Windows, which may lack a letter of the path.
    sys.stdout.reconfigure(encoding="utf-8")
    home = (args.home or Path(tempfile.mkdtemp(prefix="spyglass-check-"))).resolve()
    print(f"     in {home}", flush=True)
    try:
        run(home, args.port)
    except BaseException:
        for log in (home / "last-start.json", home / "data" / "service.err.log", *home.glob("program/*.json")):
            if log.is_file():
                print(f"--- {log.name}\n{log.read_text(encoding='utf-8', errors='replace')[-3000:]}", flush=True)
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
