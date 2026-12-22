"""The release: a tag must fit the code, and nobody can slip other code into the build.

The workflow is read as text. Every outside step is named by a full commit (a version tag can be
moved to other code), packages are installed exactly as the lock files name them, and only the
job that publishes may write.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
CHANGELOG = """# Changelog

## [Unreleased]

## [0.84.0] - 2026-12-22

### Changed
- New.

## [0.83.1] - 2026-12-03

- Old.
"""


@pytest.fixture(scope="module")
def script():
    """Import scripts/release_notes.py, which is a script and not part of the package."""
    spec = importlib.util.spec_from_file_location("spyglass_release_notes", ROOT / "scripts" / "release_notes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_notes_are_the_versions_own_part(script) -> None:
    assert script.notes("0.84.0", "0.84.0", CHANGELOG) == "### Changed\n- New.\n"
    assert script.notes("0.83.1", "0.83.1", CHANGELOG) == "- Old.\n"


@pytest.mark.parametrize(("tag", "version"), [("0.84.1", "0.84.0"), ("v0.84.0", "0.84.0"), ("", "0.84.0"),
                                              ("0.85.0", "0.85.0")])
def test_a_tag_that_does_not_fit_releases_nothing(script, tag: str, version: str) -> None:
    """Another version, another spelling, no tag, and a version the changelog does not know."""
    with pytest.raises(ValueError, match=tag or "tag"):
        script.notes(tag, version, CHANGELOG)


def test_the_script_reports_a_wrong_tag_with_an_exit_code(script, capsys) -> None:
    assert script.main(["0.0.1"]) == 1
    assert "0.0.1" in capsys.readouterr().err


def test_every_outside_step_is_named_by_a_full_commit_and_its_version() -> None:
    used = [line.strip() for line in WORKFLOW.splitlines() if "uses:" in line]
    assert len(used) >= 5
    assert [line for line in used
            if not re.search(r"uses: [\w.-]+/[\w./-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$", line)] == []


def test_packages_are_installed_only_as_the_lock_files_name_them() -> None:
    assert "npm ci" in WORKFLOW and "uv sync --frozen" in WORKFLOW
    assert re.search(r"npm (install|i)\b|pip install", WORKFLOW) is None


def test_only_the_release_job_may_write_and_it_waits_for_every_check() -> None:
    checks, release = WORKFLOW.split("\n  release:\n", 1)
    assert "permissions:\n  contents: read\n" in checks and "write" not in checks
    assert "if: startsWith(github.ref, 'refs/tags/')" in release
    assert "needs: [page, plugin]" in release
    assert "contents: write" in release


def test_every_test_file_the_workflow_names_exists() -> None:
    named = re.findall(r"\btests/[\w/.]+", WORKFLOW)
    assert len(named) >= 5
    assert [name for name in named if not (ROOT / name).exists()] == []
