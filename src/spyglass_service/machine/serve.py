"""Runs the service for a session: `python -m spyglass_service.machine.serve --home <folder>`.

The plugin's starter launches this from the program folder. It has no window and nobody watching,
so whatever keeps it from starting is written to `last-start.json` in Spyglass's home folder,
where the starter reads it and tells the session.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import threading
import traceback
from collections.abc import Callable, MutableMapping
from pathlib import Path
from typing import Protocol, TextIO

from spyglass_service import __version__
from spyglass_service.config import Settings, apply_overlay
from spyglass_service.launch.health import Health, probe_health, wait_until
from spyglass_service.launch.hold import FileHold, take_hold
from spyglass_service.launch.settings_file import HOME_VAR, ConfigError, LaunchSettings, load_settings
from spyglass_service.launch.starter import FAILURE_NAME, INSTANCE_FILE
from spyglass_service.machine.datadir import FolderVerdict, check_data_dir

logger = logging.getLogger(__name__)

# The reading browser on Windows: Edge comes with Windows, so nothing has to be downloaded.
WINDOWS_BROWSER = "msedge"
# A log over this size is moved aside at a start, so logs never grow without limit.
LOG_LIMIT_BYTES = 10_000_000
# How long a restart waits for the old service to free its port; an orderly stop takes eight
# seconds at most.
PORT_WAIT_S = 30.0
# After a stop was asked for, how long the process may take before it ends itself.
STOP_LIMIT_S = 12.0
# How long a start waits for a stopping Spyglass to leave the data folder. It frees its port first
# and ends its work after that, within the limit above.
HOLD_WAIT_S = STOP_LIMIT_S + 3.0
EXIT_FAILED = 1


class ServerLike(Protocol):
    """What this module needs from uvicorn.Server."""

    def run(self) -> None:
        """Serve until told to stop."""
        ...


ServerFactory = Callable[[Settings, Callable[[], None]], ServerLike]


def _service(settings: Settings, on_stop: Callable[[], None]) -> ServerLike:
    """The real service. Imported here, because it must load only after the logs are redirected."""
    from spyglass_service.__main__ import build_server

    return build_server(settings, started_by="plugin", on_stop=on_stop)


def prepare_environment(config: LaunchSettings,
                        environ: MutableMapping[str, str] = os.environ) -> Settings:
    """Point the process at the data folder and return the settings to run with.

    Sets the SPYGLASS_* variables, so that child processes see them too, and moves into the data
    folder, so that a stray `.env` elsewhere is never read. The values also go to Settings
    directly, so the result does not depend on which mapping `environ` is.
    """
    explicit: dict = {"data_dir": config.data_dir, "port": config.port}
    environ["SPYGLASS_DATA_DIR"] = str(config.data_dir)
    environ["SPYGLASS_PORT"] = str(config.port)
    if sys.platform == "win32":
        environ["SPYGLASS_BROWSER_CHANNEL"] = explicit["browser_channel"] = WINDOWS_BROWSER
    if config.vault_path is not None:
        environ["SPYGLASS_VAULT_PATH"] = str(config.vault_path)
        explicit["vault_path"] = config.vault_path
    os.chdir(config.data_dir)
    return apply_overlay(Settings(**explicit))


def redirect_output(data_dir: Path, limit_bytes: int = LOG_LIMIT_BYTES) -> None:
    """Send stdout and stderr to service.log and service.err.log in the data folder.

    A log over `limit_bytes` is first moved to `.1`. Neither a failed move nor a log that cannot
    be opened stops the start: the file keeps growing, or its output is dropped.
    """
    streams: list[TextIO] = []
    for name in ("service.log", "service.err.log"):
        path = data_dir / name
        try:
            if path.exists() and path.stat().st_size > limit_bytes:
                os.replace(path, path.with_name(name + ".1"))
        except OSError:
            pass  # another process has it open; a longer log is better than no start
        try:
            streams.append(open(path, "a", encoding="utf-8", errors="replace", buffering=1))
        except OSError:
            streams.append(open(os.devnull, "a", encoding="utf-8"))
    sys.stdout, sys.stderr = streams


def run(home: Path, *, wait_for_port: bool = False, server_factory: ServerFactory = _service,
        end: Callable[[int], object] = os._exit) -> int:
    """Run the service of `home` until it is stopped; return the exit code.

    Order: settings, data folder, port (a restart waits for the old service to leave it), the
    lock on the data folder (one that is just stopping gets time to leave it), logs, service.
    When another Spyglass runs this folder, this one ends quietly with 0.
    """
    os.environ[HOME_VAR] = str(home)
    failure = home / FAILURE_NAME
    try:
        config = load_settings(home / "config.json")
        if config.first_start:
            config.data_dir.mkdir(parents=True, exist_ok=True)
    except (ConfigError, OSError) as exc:
        return _fail(failure, f"Spyglass cannot use its settings. {exc}")
    if wait_for_port:
        wait_until(lambda: probe_health(config.port) is None, PORT_WAIT_S)
    # Before the lock, whose file would create the folder: a vanished folder must be reported.
    verdict, message = check_data_dir(config.data_dir, __version__, must_exist=True)
    if verdict is not FolderVerdict.OK:
        return _fail(failure, message)
    hold = _take_data(config)
    if hold is None:
        return 0
    try:
        settings = prepare_environment(config)
        redirect_output(config.data_dir)
        server_factory(settings, lambda: _end_if_stuck(end)).run()
    except SystemExit:
        # uvicorn ends this way when it cannot listen on the port, after logging the reason.
        return _fail(failure, f"Port {config.port} is in use by another program. Close it, then "
                              "open Spyglass again.")
    except Exception:
        logger.exception("The service could not run")
        traceback.print_exc()
        return _fail(failure, "Spyglass could not start. The details are in service.err.log in "
                              f"{config.data_dir}.")
    finally:
        hold.release()
    return 0


def _take_data(config: LaunchSettings) -> FileHold | None:
    """Lock the data folder; None when another Spyglass answers or still has it at the limit."""
    taken: list[FileHold] = []

    def settled() -> bool:
        hold = take_hold(config.data_dir / INSTANCE_FILE)
        taken.extend([hold] if hold is not None else [])
        return bool(taken) or isinstance(probe_health(config.port), Health)

    wait_until(settled, HOLD_WAIT_S)
    return taken[0] if taken else None


def _end_if_stuck(end: Callable[[int], object]) -> None:
    """After a stop was asked for, end the process if it is still there at the limit, so that a
    stuck thread can never keep the port or the data folder."""
    timer = threading.Timer(STOP_LIMIT_S, end, args=(0,))
    timer.daemon = True
    timer.start()


def _fail(note: Path, message: str) -> int:
    """Leave `message` for the starter and return the exit code of a failure."""
    try:
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text(json.dumps({"message": message}), encoding="utf-8")
    except OSError:
        logger.warning("Could not write %s: %s", note, message)
    return EXIT_FAILED


def main(argv: list[str] | None = None) -> int:
    """Read the command line and run the service."""
    parser = argparse.ArgumentParser(prog="spyglass-serve")
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--wait-for-port", action="store_true",
                        help="first wait for the Spyglass that started this one to leave its port")
    args = parser.parse_args(argv)
    return run(args.home, wait_for_port=args.wait_for_port)


def end_process(code: int, end: Callable[[int], object] = os._exit) -> None:
    """Write out the logs, then end the process at once: a leftover thread could otherwise keep
    it alive after the service has stopped."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None:
                stream.flush()
        except (OSError, ValueError):
            pass
    end(code)


if __name__ == "__main__":
    end_process(main())
