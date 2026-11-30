"""The release build cannot be redirected, and its files can be proven.

These checks read the workflow files as text. They hold three rules: every outside build step
is named by a full commit (a version tag can be moved to other code), packages are installed
exactly as the lock files name them, and each release file gets a build attestation and a
line in the published list of SHA-256 fingerprints.
"""

import re
from pathlib import Path

import pytest

WORKFLOWS = sorted((Path(__file__).resolve().parents[1] / ".github" / "workflows").glob("*.yml"))
RELEASE = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release.yml"
_USES = re.compile(r"^\s*(?:-\s*)?uses:\s*(\S+)", re.MULTILINE)
_PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")


def _steps_used(text: str) -> list[str]:
    """Every `uses:` reference in a workflow's text, in order."""
    return _USES.findall(text)


def test_there_is_a_workflow_to_check() -> None:
    assert RELEASE in WORKFLOWS


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.name)
def test_every_outside_step_is_named_by_a_full_commit(workflow: Path) -> None:
    used = _steps_used(workflow.read_text(encoding="utf-8"))
    assert used, "the workflow uses no outside step, so this check would prove nothing"
    assert [step for step in used if not _PINNED.match(step)] == []


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.name)
def test_every_pinned_step_names_its_version_in_a_comment(workflow: Path) -> None:
    lines = [line for line in workflow.read_text(encoding="utf-8").splitlines() if "uses:" in line]
    assert [line for line in lines if not re.search(r"#\s*v\d+\.\d+\.\d+\s*$", line)] == []


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.name)
def test_packages_are_installed_only_as_the_lock_file_names_them(workflow: Path) -> None:
    text = workflow.read_text(encoding="utf-8")
    assert re.search(r"^\s*npm (install|i)\b", text, re.MULTILINE) is None
    assert "npm ci" in text


def test_both_jobs_attest_the_files_they_build() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    attested = [step for step in _steps_used(text) if step.startswith("actions/attest@")]
    assert len(attested) == 2
    for permission in ("id-token: write", "attestations: write", "artifact-metadata: write"):
        assert text.count(permission) == 2, permission
    for released_file in ("plugin/dist/main.js", "manifest.json", ".msi"):
        assert released_file in text.split("actions/attest@", 1)[1], released_file


def test_no_job_gets_more_than_read_access_by_default() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    top_level = text.split("jobs:", 1)[0]
    assert re.search(r"^permissions:\n  contents: read\n", top_level, re.MULTILINE)


def test_the_release_carries_a_list_of_fingerprints() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    assert "SHA256SUMS.txt" in text
    upload = next(line for line in text.splitlines() if "gh release upload $env:TAG" in line)
    assert "SHA256SUMS.txt" in upload and ".msi" in upload
