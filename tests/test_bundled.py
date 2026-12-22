"""The files that ship with the code: found in a checkout, found in an installation, all packed."""

import tomllib
from pathlib import Path

import pytest

from spyglass_service.bundled import bundled

REPO = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(("name", "file"), [
    ("skills", "spyglass/SKILL.md"),
    ("browser-extension", "manifest.json"),
    ("page", "index.html"),
])
def test_each_set_is_found_in_the_checkout(name: str, file: str) -> None:
    assert (bundled(name) / file).is_file()


def test_the_installed_copy_wins_over_the_checkout(tmp_path: Path) -> None:
    package = tmp_path / "src" / "spyglass_service"
    assert bundled("page", package) == tmp_path / "frontend" / "dist"
    installed = package / "bundled" / "page"
    installed.mkdir(parents=True)
    assert bundled("page", package) == installed


def test_another_name_is_refused() -> None:
    with pytest.raises(KeyError):
        bundled("plans")


def test_every_set_is_packed_into_the_installation() -> None:
    """Without this an installed Spyglass would show the placeholder page and have no skills."""
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    packed = project["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    assert packed == {"skills": "spyglass_service/bundled/skills",
                      "browser-extension": "spyglass_service/bundled/browser-extension",
                      "frontend/dist": "spyglass_service/bundled/page"}
