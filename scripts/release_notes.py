"""Print the changelog's part about one version: `release_notes.py 0.84.0`.

The release job runs this with the pushed tag. It stops with an error when the tag is not the
version in the code or the changelog has no part about it, so that nothing is published then.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def notes(tag: str, version: str, changelog: str) -> str:
    """The text below the heading of `tag`; ValueError when the tag does not fit the code."""
    if tag != version:
        raise ValueError(f"The tag '{tag}' differs from the version in the code, '{version}'.")
    part = re.search(rf"^## \[{re.escape(tag)}\][^\n]*\n(.*?)(?=^## \[|\Z)", changelog,
                     re.MULTILINE | re.DOTALL)
    if part is None or not part[1].strip():
        raise ValueError(f"CHANGELOG.md says nothing about {tag}.")
    return part[1].strip() + "\n"


def main(argv: list[str]) -> int:
    """Print the notes for the tag given on the command line; 1 when it cannot be released."""
    code = (ROOT / "src" / "spyglass_service" / "__init__.py").read_text(encoding="utf-8")
    try:
        text = notes(argv[0] if argv else "", re.search(r'__version__ = "([^"]+)"', code)[1],
                     (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    sys.stdout.reconfigure(encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
