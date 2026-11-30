"""Entry point: `python -m spyglass_service` runs the dashboard service.

`build_server` is the one place the service is assembled; the tray launcher calls it too, so the
two entries cannot drift apart."""

import logging
from collections.abc import Callable
from pathlib import Path

import uvicorn

from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.desktop.platform_base import default_platform

logger = logging.getLogger(__name__)

# Built frontend relative to the repo layout; missing dir falls back to a placeholder page.
_SPA_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

# How long a stop waits for open connections. Claude sessions keep their MCP stream open, so
# without a limit a stop would wait for every linked Claude window to close. Three seconds plus
# the workers' own limits keep the whole stop inside eight seconds.
STOP_WAIT_S = 3


def build_server(
    settings: Settings,
    *,
    started_by: str = "developer",
    on_stop: Callable[[], None] | None = None,
    extra_app_kwargs: dict | None = None,
) -> uvicorn.Server:
    """Build the service and the uvicorn server that will run it; the caller runs it.

    settings: runtime configuration. started_by: who launched this process, reported by
    /api/health. on_stop: called by POST /api/shutdown after the server is told to exit.
    extra_app_kwargs: further keyword arguments for create_app (the launcher and tests use it).
    """
    server: uvicorn.Server | None = None

    def request_stop() -> None:
        if server is not None:
            server.should_exit = True
        if on_stop is None:
            return
        # The server is already stopping; a failure in the host's own stop is logged rather
        # than turned into a 500, so the page still learns that the stop was accepted.
        try:
            on_stop()
        except Exception:
            logger.exception("The stop callback failed; the service is stopping anyway")

    # radar=True: this is the real service, so the built-in scheduler collects, judges and
    # composes on its own; nothing else needs to be open. background_startup=True: the port
    # answers first and the slow start-up steps run afterwards, behind the starting page.
    app_kwargs = {"background_startup": True, **(extra_app_kwargs or {})}
    app = create_app(settings, spa_dir=_SPA_DIST, shutdown_handler=request_stop, radar=True,
                     started_by=started_by, desktop_platform=default_platform(),
                     **app_kwargs)
    config = uvicorn.Config(app, host=settings.host, port=settings.port, log_level="info",
                            timeout_graceful_shutdown=STOP_WAIT_S)
    server = uvicorn.Server(config)
    return server


def main() -> None:
    """Load settings, build the server, and serve it on the configured binding. POST
    /api/shutdown stops this process."""
    build_server(Settings()).run()


if __name__ == "__main__":
    main()
