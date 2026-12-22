"""Check that Claude Code, opened in the vault, is not sent to ANOTHER Spyglass.

A session finds Spyglass's tools through the plugin, whichever folder it is opened in. A vault can
still name a Spyglass of its own in its `.mcp.json`, for example one that an older version wrote or
that belongs to a test copy on another port. A session opened there would then have the tools of
two services, and could look for an item in the wrong database. This module reads the file and
compares the address in it with the address of the running service, so the hand-off can refuse
with a plain reason instead.

Nothing is written here. A file that is missing, unreadable or malformed never raises.
"""

import json
import logging
from pathlib import Path
from urllib.parse import urlsplit

from spyglass_service.vault_leftovers import SERVER_NAME

logger = logging.getLogger(__name__)

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "0.0.0.0"})


def service_address(settings) -> str:
    """The address of this running service, as a session on the same machine reaches it."""
    # 127.0.0.1, not localhost: the service listens on IPv4 only, and on Windows "localhost"
    # can mean the IPv6 address first.
    return f"http://127.0.0.1:{settings.port}"


def _servers(vault: Path) -> dict:
    """The `mcpServers` object of the vault's `.mcp.json`; {} when absent or unusable, because a
    session then takes no server from the file either."""
    path = vault / ".mcp.json"
    if not path.exists():
        return {}
    try:
        # utf-8-sig: Notepad and Windows PowerShell 5 save JSON with a byte-order mark.
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        logger.warning("%s cannot be read as JSON", path)
        return {}
    servers = data.get("mcpServers", {}) if isinstance(data, dict) else {}
    return servers if isinstance(servers, dict) else {}


def _is_spyglass_entry(name: str, entry: dict) -> bool:
    """True for the entry the service writes, or a local `/mcp/` entry named like one."""
    if name == SERVER_NAME:
        return True
    url = entry.get("url")
    if not name.lower().startswith(SERVER_NAME) or not isinstance(url, str):
        return False
    parts = urlsplit(url)
    return parts.hostname in LOCAL_HOSTS and parts.path.rstrip("/").endswith("/mcp")


def _where(url: str) -> tuple[bool, int | None, str]:
    """(is a local address, its port, how to name it) for an entry's address."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False, None, url
    local = parts.hostname in LOCAL_HOSTS
    return local, port, f"port {port}" if local and port else url


def tool_server_problem(settings) -> str | None:
    """Why a session opened in the vault could reach another Spyglass, or None when it cannot.

    No problem without a Spyglass entry, because the plugin brings the tools, and none when any
    Spyglass entry points at this service's port on a local address. An entry that runs Spyglass as a
    command (no address) cannot be compared and is left alone.
    """
    vault = getattr(settings, "vault_path", None)
    if vault is None:
        return None
    servers = _servers(Path(vault))
    found = {name: entry for name, entry in servers.items()
             if isinstance(entry, dict) and _is_spyglass_entry(str(name), entry)}
    if not found:
        return None
    others: list[str] = []
    for name, entry in sorted(found.items(), key=lambda pair: pair[0] != SERVER_NAME):
        url = entry.get("url")
        if not isinstance(url, str):
            return None
        local, port, label = _where(url)
        if local and port == settings.port:
            return None
        others.append(label)
    return (f"The .mcp.json file in this vault connects Claude Code to another Spyglass "
            f"({others[0]}), not this one (port {settings.port}), so a session could look for your "
            "items in the wrong one. Take the spyglass entry out of that file, then try again.")
