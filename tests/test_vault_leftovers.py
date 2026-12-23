"""Taking back what older versions wrote into the vault, and nothing else."""

import hashlib
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spyglass_service import vault_leftovers
from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.vault_leftovers import remove_leftovers

TEXT = "---\nname: spyglass\n---\nThe shipped skill.\n"
OURS = {"type": "http", "url": "http://127.0.0.1:7777/mcp/"}


@pytest.fixture(autouse=True)
def _one_shipped_skill(monkeypatch) -> None:
    """The tests ship one short skill instead of the real four."""
    digest = hashlib.sha256(TEXT.encode()).hexdigest()
    monkeypatch.setattr(vault_leftovers, "_SHIPPED_SKILLS", {"spyglass": digest})


def _skill(vault: Path, text: str = TEXT) -> Path:
    path = vault / ".claude" / "skills" / "spyglass" / "SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def _servers(vault: Path, servers: dict, **more) -> Path:
    path = vault / ".mcp.json"
    path.write_text(json.dumps({"mcpServers": servers, **more}), encoding="utf-8")
    return path


@pytest.mark.parametrize("text", [TEXT, TEXT.replace("\n", "\r\n")])
def test_an_untouched_skill_copy_goes_with_its_folder(tmp_path: Path, text: str) -> None:
    copy = _skill(tmp_path, text)
    other = tmp_path / ".claude" / "skills" / "mine" / "SKILL.md"
    other.parent.mkdir()
    other.write_text("mine")
    assert remove_leftovers(tmp_path, 7777) == ["spyglass"]
    assert not copy.parent.exists() and other.exists()


def test_a_changed_skill_stays(tmp_path: Path) -> None:
    copy = _skill(tmp_path, TEXT + "My own line.\n")
    assert remove_leftovers(tmp_path, 7777) == [] and copy.exists()


def test_a_folder_with_other_files_stays(tmp_path: Path) -> None:
    copy = _skill(tmp_path)
    (copy.parent / "notes.md").write_text("mine")
    assert remove_leftovers(tmp_path, 7777) == ["spyglass"]
    assert [p.name for p in copy.parent.iterdir()] == ["notes.md"]


def test_only_the_spyglass_entry_leaves_the_file(tmp_path: Path) -> None:
    path = _servers(tmp_path, {"spyglass": OURS, "obsidian": {"command": "x"}}, note="ü")
    assert remove_leftovers(tmp_path, 7777) == [".mcp.json entry"]
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "mcpServers": {"obsidian": {"command": "x"}}, "note": "ü"}
    assert [p.name for p in tmp_path.iterdir()] == [".mcp.json"]


@pytest.mark.parametrize("entry", [
    {**OURS, "headers": {"X": "1"}},                             # the reader added something
    {"type": "http", "url": "http://127.0.0.1:7790/mcp/"},       # another Spyglass
    {"command": "spyglass"},
])
def test_an_entry_spyglass_did_not_write_like_this_stays(tmp_path: Path, entry: dict) -> None:
    path = _servers(tmp_path, {"spyglass": entry})
    before = path.read_bytes()
    assert remove_leftovers(tmp_path, 7777) == [] and path.read_bytes() == before


@pytest.mark.parametrize("text", ["{not json", "[]", '{"mcpServers": []}', ""])
def test_a_file_of_another_shape_stays(tmp_path: Path, text: str) -> None:
    (tmp_path / ".mcp.json").write_text(text, encoding="utf-8")
    assert remove_leftovers(tmp_path, 7777) == []
    assert (tmp_path / ".mcp.json").read_text(encoding="utf-8") == text


def test_an_empty_vault_has_nothing_to_remove(tmp_path: Path) -> None:
    assert remove_leftovers(tmp_path, 7777) == [] and list(tmp_path.iterdir()) == []


def test_a_file_that_cannot_be_written_never_stops_the_start(tmp_path: Path, monkeypatch) -> None:
    path = _servers(tmp_path, {"spyglass": OURS})

    def refuse(self, target):
        raise PermissionError("in use")

    monkeypatch.setattr(Path, "replace", refuse)
    assert remove_leftovers(tmp_path, 7777) == []
    assert "spyglass" in path.read_text(encoding="utf-8")
    assert [p.name for p in tmp_path.iterdir()] == [".mcp.json"]


@pytest.mark.parametrize(("started_by", "stays"), [("plugin", False), ("developer", True)])
def test_only_the_plugins_service_cleans_the_vault(tmp_path: Path, started_by: str,
                                                   stays: bool) -> None:
    vault = tmp_path / "vault"
    copy = _skill(vault)
    app = create_app(Settings(_env_file=None, data_dir=tmp_path / "data", vault_path=vault),
                     started_by=started_by)
    with TestClient(app):
        assert copy.exists() is stays


def _link(link: Path, target: Path) -> None:
    """A link to the folder `target`: a junction on Windows, which needs no special right."""
    link.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


@pytest.mark.parametrize("linked", [".claude", ".claude/skills", ".claude/skills/spyglass"])
def test_a_linked_folder_is_left_alone(tmp_path: Path, linked: str) -> None:
    """What lies behind a link may serve other programs too."""
    copy = _skill(tmp_path / "shared")
    vault = tmp_path / "vault"
    _link(vault / linked, tmp_path / "shared" / linked)
    assert remove_leftovers(vault, 7777) == [] and copy.exists() and (vault / linked).exists()


def test_a_half_written_file_that_stays_never_stops_the_start(tmp_path: Path, monkeypatch) -> None:
    _servers(tmp_path, {"spyglass": OURS})

    def refuse(self, *given, **more):
        raise PermissionError("in use")

    monkeypatch.setattr(Path, "replace", refuse)
    monkeypatch.setattr(Path, "unlink", refuse)
    assert remove_leftovers(tmp_path, 7777) == []
