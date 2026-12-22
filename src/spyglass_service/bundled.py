"""Finds the files that ship with the code: the skills, the browser extension and the built page.

The service runs from an environment of its own, where these files are part of the installed
package (see `force-include` in pyproject.toml). In a source checkout they are at the top of the
repository instead, so a developer sees a change without installing again.
"""

from pathlib import Path

_PACKAGE = Path(__file__).resolve().parent
# Where each set of files is in the repository, two folders above the package.
_IN_REPOSITORY = {
    "skills": Path("skills"),
    "browser-extension": Path("browser-extension"),
    "page": Path("frontend") / "dist",
}


def bundled(name: str, package: Path = _PACKAGE) -> Path:
    """The folder of one set: "skills", "browser-extension" or "page"; it need not exist.

    package: the folder of the package, replaced only by the tests. Raises KeyError for another
    name.
    """
    in_repository = _IN_REPOSITORY[name]
    installed = package / "bundled" / name
    return installed if installed.is_dir() else package.parents[1] / in_repository
