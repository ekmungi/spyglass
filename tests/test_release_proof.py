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


def _step(text: str, name: str) -> str:
    """The text of the step called `name`, from its name to the next step."""
    start = text.index(f"- name: {name}\n")
    following = text.find("\n      - ", start)
    return text[start:] if following < 0 else text[start:following]


def _subjects(step: str) -> list[str]:
    """The files an attestation step names: the lines below `subject-path: |` up to the first
    empty line, which ends the list (a comment for the next step may follow it)."""
    listed = step.split("subject-path: |\n", 1)[1].split("\n\n", 1)[0]
    return [line.strip() for line in listed.splitlines() if line.strip()]


def test_the_plugin_job_attests_exactly_the_two_plugin_files() -> None:
    step = _step(RELEASE.read_text(encoding="utf-8"), "Attest the plugin files")
    assert "uses: actions/attest@" in step
    assert _subjects(step) == ["manifest.json", "plugin/dist/main.js"]


def test_the_installer_job_attests_the_msi_and_the_setup_program() -> None:
    step = _step(RELEASE.read_text(encoding="utf-8"), "Attest the MSI and the setup .exe")
    assert "uses: actions/attest@" in step
    assert _subjects(step) == [
        "installer/Output/Spyglass-${{ needs.release.outputs.version }}.msi",
        "installer/Output/Spyglass-Setup-${{ needs.release.outputs.version }}.exe",
    ]


def test_the_plugin_files_are_attested_before_they_are_published() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    assert text.index("name: Build plugin bundle") < text.index("name: Attest the plugin files")
    assert text.index("name: Attest the plugin files") < text.index(
        "name: Publish release with plugin assets")


def test_each_job_has_the_permissions_to_publish_and_to_attest() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    release_job, installer_job = text.split("\n  installer:", 1)
    for job in (release_job.split("jobs:", 1)[1], installer_job):
        block = job.split("permissions:\n", 1)[1].split("\n    outputs:", 1)[0].split("\n    env:", 1)[0]
        granted = sorted(line.strip() for line in block.splitlines() if line.strip())
        assert granted == ["artifact-metadata: write", "attestations: write",
                           "contents: write", "id-token: write"]


def test_the_plugin_fingerprints_travel_from_the_job_that_builds_them() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    sums = _step(text, "Fingerprint the plugin files")
    assert "id: sums" in sums
    assert "sha256sum manifest.json" in sums and "sha256sum plugin/dist/main.js" in sums
    for name in ("manifest_sha256", "main_js_sha256"):
        assert f'{name}=$(' in sums
        assert f"{name}: ${{{{ steps.sums.outputs.{name} }}}}" in text
        assert f"{name.upper()}: ${{{{ needs.release.outputs.{name} }}}}" in text
    listing = _step(text, "Write the list of fingerprints")
    assert "$env:MANIFEST_SHA256  manifest.json" in listing
    assert "$env:MAIN_JS_SHA256  main.js" in listing
    assert "$msiHash  $msi" in listing


def test_no_job_gets_more_than_read_access_by_default() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    top_level = text.split("jobs:", 1)[0]
    assert re.search(r"^permissions:\n  contents: read\n", top_level, re.MULTILINE)


def test_the_release_carries_a_list_of_fingerprints() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    assert "SHA256SUMS.txt" in text
    upload = next(line for line in text.splitlines() if "gh release upload $env:TAG" in line)
    assert "SHA256SUMS.txt" in upload and ".msi" in upload
