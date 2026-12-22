"""What the service answers while it is still starting, and the rule that nothing writes yet.

Three parts read the start-up state (`startup_state.StartupState`):

- `StartupGate`, a request rule: only the "Spyglass is starting" page while nothing is ready, and
  no request that changes something while the database is still being checked for damage.
- `guard_writes`, a rule on the database connections: while the database is being checked, every
  connection is read-only, so a read address that writes as a side effect cannot write either.
- `refused_write_response`, which turns a write the database refused into the same plain notice.
"""

import json
from html import escape

from sqlalchemy import Engine, event
from sqlalchemy.exc import OperationalError
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from spyglass_service.startup_state import (
    DAMAGED_NOTICE,
    RETRY_AFTER_S,
    STILL_STARTING,
    Phase,
    StartupState,
)

# Requests that only read. Everything else may change something.
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# Addresses that answer in every phase: the health address tells the plugin and the starting page
# where the start stands, and a stop must work at any time.
_ALWAYS_OPEN = frozenset({"/api/health", "/api/shutdown"})
# Prefixes that are never a page: the data addresses and the tool server.
_DATA_PREFIXES = ("/api/", "/mcp")
# Files the starting page itself may load during the first start.
_STATIC_PREFIXES = ("/assets/",)
_STATIC_PATHS = frozenset({"/favicon.svg"})
# The starting page's own script. The page's security rules allow no inline script, so it is a
# file of its own, served from this service.
SCRIPT_PATH = "/starting.js"
# What SQLite says when a write reaches a read-only connection.
_READ_ONLY_ERROR = "readonly database"
# The marker a connection carries once it has been made read-only.
_READ_ONLY_KEY = "spyglass_read_only"

FAILED_TEXT = (
    "Spyglass could not finish starting. The file service.err.log in your Spyglass data folder "
    "says why. Ask your Claude Code or Codex session to stop Spyglass, then open it again."
)

_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Spyglass is starting</title>
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<noscript><meta http-equiv="refresh" content="3"></noscript>
<style>
  :root {{ color-scheme: light dark; --paper: #f8f8f7; --ink: #2b2c2e; --muted: #5f6063;
          --accent: #4a5f86; --rule: #dbdbd7; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --paper: #262624; --ink: #f2f2f1; --muted: #a7a8ab; --accent: #9eb6e1;
            --rule: #535350; }}
  }}
  html, body {{ height: 100%; margin: 0; }}
  body {{ background: var(--paper); color: var(--ink); display: grid; place-items: center;
         font: 16px/1.5 system-ui, "Segoe UI", sans-serif; }}
  main {{ width: min(28rem, 86vw); }}
  h1 {{ font-size: 1.5rem; font-weight: 600; margin: 0 0 .5rem; }}
  p {{ margin: 0 0 .5rem; color: var(--muted); }}
  #step {{ color: var(--ink); min-height: 1.5em; }}
  .bar {{ height: 3px; background: var(--rule); border-radius: 2px; overflow: hidden;
          margin: 1.25rem 0; }}
  .bar i {{ display: block; height: 100%; width: 35%; background: var(--accent);
            border-radius: 2px; animation: slide 1.6s ease-in-out infinite; }}
  @keyframes slide {{ from {{ margin-left: -35%; }} to {{ margin-left: 100%; }} }}
  @media (prefers-reduced-motion: reduce) {{ .bar i {{ animation: none; width: 100%; }} }}
  .failed .bar {{ display: none; }}
</style>
</head>
<body>
<main{main_class}>
  <h1 id="title">{title}</h1>
  <p id="step">{step}</p>
  <div class="bar" aria-hidden="true"><i></i></div>
  <p id="seconds">{seconds}</p>
</main>
<script src="{script}"></script>
</body>
</html>
"""

# Asks the health address once a second: shows the step and the seconds, loads the real page as
# soon as the start is over, and shows the failure text when the start failed.
_SCRIPT = """(function () {
  var began = Date.now();
  var stopped = false;
  var title = document.getElementById('title');
  var step = document.getElementById('step');
  var seconds = document.getElementById('seconds');
  function sentence(text) { return text.charAt(0).toUpperCase() + text.slice(1); }
  function tick() {
    if (stopped) { return; }
    var passed = Math.max(0, Math.round((Date.now() - began) / 1000));
    seconds.textContent = passed + ' s';
  }
  function ask() {
    fetch('/api/health', { cache: 'no-store' })
      .then(function (reply) { return reply.json(); })
      .then(function (health) {
        if (health.status === 'failed') {
          stopped = true;
          document.querySelector('main').className = 'failed';
          title.textContent = 'Spyglass could not start';
          step.textContent = FAILED_TEXT;
          seconds.textContent = '';
          return;
        }
        if (health.status !== 'starting') { stopped = true; window.location.reload(); return; }
        if (typeof health.elapsed === 'number') { began = Date.now() - health.elapsed * 1000; }
        step.textContent = health.step ? sentence(health.step) : 'Getting ready';
      })
      .catch(function () { /* the service is busy or restarting; ask again */ })
      .then(function () { if (!stopped) { window.setTimeout(ask, 1000); } });
  }
  window.setInterval(tick, 1000);
  tick();
  ask();
})();
""".replace("FAILED_TEXT", json.dumps(FAILED_TEXT))


def starting_page(state: StartupState) -> str:
    """The "Spyglass is starting" page as it stands now (the script keeps it current)."""
    failed = state.phase is Phase.FAILED
    step = state.step()
    return _PAGE.format(
        main_class=' class="failed"' if failed else "",
        title="Spyglass could not start" if failed else "Spyglass is starting",
        step=escape(FAILED_TEXT if failed else (step[:1].upper() + step[1:] if step else "Getting ready")),
        seconds="" if failed else f"{round(state.elapsed())} s",
        script=SCRIPT_PATH,
    )


def still_starting_response() -> JSONResponse:
    """The plain notice a refused request gets, with the hint when to try again."""
    return JSONResponse(status_code=503, content={"detail": STILL_STARTING, "status": "starting"},
                        headers={"Retry-After": str(RETRY_AFTER_S), "Cache-Control": "no-store"})


def refused_write_response(state: StartupState, exc: OperationalError) -> JSONResponse | None:
    """The plain notice for a write the database refused because of this start; None otherwise.

    After a failed damage check the database stays read-only, and a write gets the sentence the
    damaged state has always answered with. None means the failure has another cause (a database
    file that is read-only on disk, a full disk), which the caller must not hide behind "still
    starting".
    """
    if _READ_ONLY_ERROR not in str(exc):
        return None
    if state.phase is Phase.DAMAGED:
        return JSONResponse(status_code=409, content={"detail": DAMAGED_NOTICE})
    if state.refused_write_is_startup():
        return still_starting_response()
    return None


def guard_writes(engine: Engine, state: StartupState) -> None:
    """Make every connection read-only while the database is being checked for damage, and for
    good once that check has failed.

    SQLite's own switch (`PRAGMA query_only`) refuses every write on a connection. The switch is
    set when a connection is handed out, and only when its present setting differs from what the
    state asks for, so a ready service pays nothing for it.
    """

    @event.listens_for(engine, "checkout")
    def _match_state(dbapi_connection, record, _proxy) -> None:
        wanted = state.read_only
        if bool(record.info.get(_READ_ONLY_KEY, False)) == wanted:
            return
        cursor = dbapi_connection.cursor()
        cursor.execute(f"PRAGMA query_only = {1 if wanted else 0}")
        cursor.close()
        record.info[_READ_ONLY_KEY] = wanted


class StartupGate:
    """Request rule for a service that is still starting (see the module's first lines).

    app: the next part of the service. state: the start-up state, read for every request.
    """

    def __init__(self, app: ASGIApp, state: StartupState) -> None:
        self.app = app
        self.state = state

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Answer the request here when the start does not allow it yet; pass it on otherwise."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        answer = self._answer(scope["path"], scope["method"])
        if answer is None:
            await self.app(scope, receive, send)
            return
        await answer(scope, receive, send)

    def _answer(self, path: str, method: str) -> Response | None:
        """This rule's own answer to a request, or None when the request may go on."""
        state = self.state
        if path in _ALWAYS_OPEN:
            return None
        if state.pages_blocked:
            if path == SCRIPT_PATH:
                return Response(_SCRIPT, media_type="text/javascript",
                                headers={"Cache-Control": "no-store"})
            if path in _STATIC_PATHS or path.startswith(_STATIC_PREFIXES):
                return None
            if method in ("GET", "HEAD") and not path.startswith(_DATA_PREFIXES):
                return HTMLResponse(starting_page(state), headers={"Cache-Control": "no-store"})
            return still_starting_response()
        if state.phase is Phase.CHECKING and method not in _SAFE_METHODS:
            return still_starting_response()
        return None
