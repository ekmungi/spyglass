"""Takes back what Spyglass 0.83.1 and older wrote into the vault for Claude Code.

Those versions copied their four skills into `<vault>/.claude/skills` and added their tool server
to `<vault>/.mcp.json`. Both now come with the plugin, so the copies would show every skill twice
and offer a server that fails whenever Spyglass is closed. Only what is exactly as Spyglass wrote
it is removed: a skill the reader changed, another server or an entry with other fields stays,
and so does whatever lies behind a link, because it may serve other programs too.
Nothing here ever raises.
"""

import contextlib
import hashlib
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SERVER_NAME = "spyglass"

# The SHA-256 of each skill as those versions shipped it, with Unix line ends.
_SHIPPED_SKILLS = {
    "spyglass": "d8f7262dab13360485b477b38b66978e056136a8d464ba0925a6e159d6ae365a",
    "spyglass-file": "8d0b49b7b4a2dbb8cdba3a1b45148608b19720dcfd7a0b3954e4171d02280ffb",
    "spyglass-inbox": "3658a074e1597e3c47d1997ea9f8b8be9940f20e5b47788bca0bf5f316bf3ba5",
    "spyglass-preferences": "d9b4f1d52d70bca70012ed0d9a0cffd3be00e857da8b3e95745f1b16de35d0c4",
}


def remove_leftovers(vault: Path, port: int) -> list[str]:
    """Remove the untouched skill copies and the tool server entry; return what was removed.

    port: the port of this service, which an entry written by an older Spyglass names.
    """
    removed = [name for name, digest in _SHIPPED_SKILLS.items() if _remove_skill(vault, name, digest)]
    return [*removed, ".mcp.json entry"] if _remove_entry(vault / ".mcp.json", port) else removed


def _remove_skill(vault: Path, name: str, digest: str) -> bool:
    """Delete one skill copy when it is the shipped text, and its folder when that is then empty."""
    copy = vault / ".claude" / "skills" / name / "SKILL.md"
    try:
        if not _is_in_place(vault, copy):
            return False
        # Git may have given the shipped file Windows line ends; the text is still the same.
        text = copy.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(text).hexdigest() != digest:
            return False
        copy.unlink()
    except FileNotFoundError:
        return False
    except OSError:
        logger.warning("Could not remove the old skill copy %s", copy, exc_info=True)
        return False
    try:
        copy.parent.rmdir()  # refuses a folder that still holds something
    except OSError:
        pass
    return True


def _remove_entry(path: Path, port: int) -> bool:
    """Take the entry an older Spyglass wrote out of the vault's `.mcp.json`; keep all the rest."""
    try:
        if not _is_in_place(path.parent, path):
            return False
        # utf-8-sig: Notepad and Windows PowerShell 5 save JSON with a byte-order mark.
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    written = {"type": "http", "url": f"http://127.0.0.1:{port}/mcp/"}
    if not isinstance(servers, dict) or servers.get(SERVER_NAME) != written:
        return False
    kept = {**data, "mcpServers": {k: v for k, v in servers.items() if k != SERVER_NAME}}
    partial = path.with_name(path.name + ".new")
    try:
        partial.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        partial.replace(path)
    except OSError:
        logger.warning("Could not take the old spyglass entry out of %s", path, exc_info=True)
        with contextlib.suppress(OSError):
            partial.unlink(missing_ok=True)
        return False
    return True


def _is_in_place(vault: Path, path: Path) -> bool:
    """Whether `path` really lies in the vault, with no link between the two."""
    return path.resolve() == vault.resolve() / path.relative_to(vault)
