"""Shared look: the one choice of light or dark on this computer, and the check that this copy was not changed by hand.

The choice stands in .appearance/choice.json in the user's folder: the mode auto (as the computer), light, split (light with
a dark side panel) or dark. Split is written as light with "side": "dark", so that an app with an older copy shows light.
Nothing here needs that file. Without it, or with a damaged one, the app keeps its own setting.
This file is part of a copy, like look.css and look.json beside it, so do not change it here.
"""

import hashlib
import json
import os
import re
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
FOLDER = "APPEARANCE_DIR"  # A test names another folder with this variable, so that it never meets the real choice.
NEWEST = "SHARED_LOOK_NEWEST"  # Names a JSON file that holds the newest version, for the check of a copy.
MODES = ("auto", "light", "split", "dark")
SPLIT = {"mode": "light", "side": "dark"}  # What the file holds for the mode split.
LONGEST = 10_000  # Bytes. The real file has less than forty.
OWN = re.compile(r'"own": "[0-9a-f]*"')


def choice_file() -> Path:
    """Where the choice stands."""
    return Path(os.environ.get(FOLDER) or Path.home() / ".appearance") / "choice.json"


def read_mode() -> str | None:
    """The chosen mode (one of MODES), or None when nobody chose one and the app's own setting holds."""
    try:
        content = _patiently(_content, (0.005, 0.01, 0.02, 0.04, 0.08))
        choice = json.loads(content.decode("utf-8-sig")) if len(content) <= LONGEST else {}
        mode = "split" if SPLIT.items() <= choice.items() else choice["mode"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None
    return mode if mode in MODES else None


def save_mode(mode: str) -> None:
    """Write what the reader chose.

    Raises ValueError when it is no mode, and OSError when the file cannot be written. The app then keeps the change in its
    own setting, and shows that one until a later choice could be saved.
    """
    if mode not in MODES:
        raise ValueError(f"The mode is one of {', '.join(MODES)}.")
    _write(json.dumps(SPLIT if mode == "split" else {"mode": mode}) + "\n")


def _content() -> bytes:
    with open(choice_file(), "rb") as file:
        return file.read(LONGEST + 1)


def _patiently(act: Callable[[], Any], pauses: tuple[float, ...]) -> Any:
    """Does it, and again after each pause when Windows refuses, which it does for a moment while another app is at the file."""
    for pause in pauses:
        try:
            return act()
        except PermissionError:
            time.sleep(pause)
    return act()


def _write(text: str) -> None:
    """Writes beside the old file and renames, so that nobody reads half a file."""
    file = choice_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    number, name = tempfile.mkstemp(prefix="choice-", suffix=".new", dir=file.parent)
    try:
        with open(number, "w", encoding="utf-8", newline="\n") as new:
            new.write(text)
        _patiently(lambda: os.replace(name, file), (0.02, 0.05, 0.1, 0.2, 0.4))
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def digest_of(name: str, content: bytes) -> str:
    """The sum of a file of the copy. Git can change the ends of lines in a text, and that is no change by hand."""
    return hashlib.sha256(content if name.endswith(".woff2") else content.replace(b"\r\n", b"\n")).hexdigest()


def copy_faults(folder: Path = HERE, newest: int | None = None) -> list[str]:
    """What is wrong with a copy, in sentences; an empty list when nothing is. A test of the app calls this.

    Without `newest`, the variable SHARED_LOOK_NEWEST can name a JSON file with the newest version. Without both, only a
    change by hand is found, because a copy alone cannot know that a newer one exists.
    """
    folder = Path(folder)
    try:
        text = (folder / "look.json").read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
        look = json.loads(text)
        version, own, files = look["version"], look["own"], dict(look["files"])
    except (OSError, ValueError, KeyError, TypeError):
        return ["look.json is missing or damaged, so this is no copy of the shared look."]
    faults = []
    if hashlib.sha256(OWN.sub('"own": ""', text, count=1).encode()).hexdigest() != own:
        faults.append("look.json was changed by hand.")
    for name, digest in files.items():
        try:
            if digest_of(name, (folder / name).read_bytes()) != digest:
                faults.append(f"{name} was changed by hand.")
        except OSError:
            faults.append(f"{name} is missing.")
    if newest is None and os.environ.get(NEWEST):
        try:
            newest = int(json.loads(Path(os.environ[NEWEST]).read_text(encoding="utf-8"))["version"])
        except (OSError, ValueError, KeyError, TypeError):
            faults.append(f"The file that {NEWEST} names does not say a version.")
    if newest is not None and version != newest:
        faults.append(f"This copy has version {version}, and the newest is version {newest}.")
    return faults
