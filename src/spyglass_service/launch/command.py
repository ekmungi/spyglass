"""The one script the plugin runs: `command.py tools | open | status | stop | setup`.

`tools` is the tool server that Claude Code and Codex start with a session. The others do from a
command line what the tools of the same name do. `setup` is the background installation, which
`open` starts. The script runs from the plugin's folder with any Python, before Spyglass is
installed, so it first makes Spyglass's own code importable from there.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

_SOURCE = str(Path(__file__).resolve().parents[2])
# Running a file puts its own folder first on the search path, where this package's modules could
# hide others of the same name.
sys.path[:] = [_SOURCE, *(entry for entry in sys.path if entry != str(Path(__file__).resolve().parent))]


def main(argv: list[str] | None = None) -> int:
    """Run one command; 0 unless it failed."""
    parser = argparse.ArgumentParser(prog="spyglass", description="Spyglass from the command line")
    parser.add_argument("command", choices=("tools", "open", "status", "stop", "setup"))
    parser.add_argument("--home", help="Spyglass's home folder (default: ~/.spyglass)")
    parser.add_argument("--uv", help="the uv program that installs the packages")
    args = parser.parse_args(argv)
    if args.uv:
        os.environ["UV"] = args.uv

    from spyglass_service.launch import helper, starter
    from spyglass_service.launch.independent import open_page
    from spyglass_service.launch.settings_file import HOME_VAR, home

    if args.home and Path(args.home) != home():
        # A process that Windows started has none of the session's variables. Without this one, a
        # test folder would take over the settings, and so the data, of the reader's own Spyglass.
        os.environ[HOME_VAR] = args.home
    if args.command == "tools":
        helper.main()
        return 0
    spyglass = starter.Starter(home())
    actions = {"open": spyglass.ensure_running, "status": spyglass.status, "stop": spyglass.stop,
               "setup": spyglass.set_up_and_start}
    outcome = actions[args.command]()
    if args.command == "open" and outcome.usable:
        open_page(outcome.url)
    # The windowless Python that runs the background installation has no output to write to.
    if sys.stdout is not None:
        print(outcome.message)
    return 1 if outcome.state == starter.FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
