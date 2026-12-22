"""The files Claude Code and Codex read: they agree with each other and with the code."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import spyglass_service

ROOT = Path(__file__).resolve().parents[1]
VERSION = spyglass_service.__version__
SKILLS = sorted((ROOT / "skills").glob("*/SKILL.md"))


def _read(name: str) -> dict:
    """A JSON file of the repository."""
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", [".claude-plugin/plugin.json", ".codex-plugin/plugin.json",
                                  "browser-extension/manifest.json"])
def test_every_file_names_the_version_of_the_code(name: str) -> None:
    """A plugin is updated only when its version changes, so a forgotten one would never arrive."""
    assert _read(name)["version"] == VERSION


def test_the_changelog_begins_with_this_version() -> None:
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.findall(r"^## \[(\d[^\]]*)\]", changelog, re.MULTILINE)[0] == VERSION


def test_both_programs_list_the_plugin_at_the_root_of_the_repository() -> None:
    """The marketplace is the repository itself, with one plugin that has the same name everywhere."""
    claude, codex = _read(".claude-plugin/marketplace.json"), _read(".agents/plugins/marketplace.json")
    assert claude["name"] == codex["name"] == "spyglass"
    assert [(p["name"], p["source"]) for p in claude["plugins"]] == [("spyglass", "./")]
    assert [(p["name"], p["source"]["path"]) for p in codex["plugins"]] == [("spyglass", "./")]
    assert _read(".claude-plugin/plugin.json")["name"] == _read(".codex-plugin/plugin.json")["name"] == "spyglass"


def test_both_programs_start_the_same_tool_server() -> None:
    """Claude Code names the plugin's folder in the command; Codex starts the command inside it."""
    claude = _read(".claude-plugin/plugin.json")["mcpServers"]["spyglass"]
    codex = _read(_read(".codex-plugin/plugin.json")["mcpServers"])["mcpServers"]["spyglass"]
    folder = ["--directory", "${CLAUDE_PLUGIN_ROOT}"]
    at = claude["args"].index(folder[0])
    assert claude["args"][at:at + 2] == folder
    assert claude["command"] == codex["command"] == "uv"
    assert claude["args"][:at] + claude["args"][at + 2:] == codex["args"]
    assert codex["cwd"] == "./"
    assert (ROOT / codex["args"][-2]).is_file()


@pytest.mark.parametrize("skill", SKILLS, ids=lambda path: path.parent.name)
def test_a_skill_has_the_name_of_its_folder_and_says_when_to_use_it(skill: Path) -> None:
    head = skill.read_text(encoding="utf-8").split("---", 2)[1]
    assert re.search(rf"^name: {re.escape(skill.parent.name)}$", head, re.MULTILINE)
    assert re.search(r"^description: \S.{40,}", head, re.MULTILINE)


def test_the_plugin_brings_these_skills() -> None:
    assert [path.parent.name for path in SKILLS] == [
        "open", "spyglass", "spyglass-file", "spyglass-inbox", "spyglass-preferences", "stop"]
