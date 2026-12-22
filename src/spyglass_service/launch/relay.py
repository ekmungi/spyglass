"""Passing one session's tool calls on to the running service's tool server.

The service speaks the web form of the Model Context Protocol (MCP): each message is a POST, and
the answer comes back as plain JSON or as a short event stream. The service knows a session by an
id it hands out, so one `Relay` keeps one id for the life of its Claude Code or Codex session.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

from spyglass_service import __version__
from spyglass_service.launch.health import wait_until

PROTOCOL = "2025-06-18"
SESSION_HEADER = "Mcp-Session-Id"
# A tool may read a long page or run a judging step; the session's own limit ends it earlier.
CALL_TIMEOUT_S = 600.0
# A service that has just started answers its address before its tools: it first checks the database
# and refuses messages meanwhile. This is how long a message is offered again.
STARTING_WAIT_S = 40.0


class RelayError(RuntimeError):
    """The service could not take or answer a message."""


class Relay:
    """One conversation with the tool server at `http://127.0.0.1:<port>/mcp/`."""

    def __init__(self, client: str = "plugin") -> None:
        """client: the program this session runs in, which the service sees as the client's name."""
        self._client = client
        self._session: str | None = None
        self._port: int | None = None
        self._lock = threading.Lock()
        # No proxy may ever sit between the session and this computer.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(self, port: int, message: dict) -> dict:
        """Send the request `message` and return the service's whole answer to it.

        A service that was restarted no longer knows the id; one new introduction repairs that.
        """
        for fresh in (False, True):
            session = self._introduce(port, again=fresh)
            try:
                return self._post(port, message, session)[0]
            except urllib.error.HTTPError as exc:
                # 404: an unknown id. 400: some versions answer that instead.
                if fresh or exc.code not in (400, 404):
                    raise RelayError(f"Spyglass answered with the error {exc.code}.") from exc
            except (OSError, ValueError) as exc:
                raise RelayError(f"Spyglass did not answer: {exc}") from exc
        raise RelayError("Spyglass did not accept this session.")

    def _introduce(self, port: int, again: bool) -> str | None:
        """The id of this session, asking the service for one when there is none for `port`."""
        with self._lock:
            if not again and self._port == port and self._session is not None:
                return self._session
            hello = {"jsonrpc": "2.0", "id": "hello", "method": "initialize", "params": {
                "protocolVersion": PROTOCOL, "capabilities": {},
                "clientInfo": {"name": self._client, "version": __version__}}}
            try:
                _answer, self._session = self._post(port, hello, None)
                self._port = port
                self._post(port, {"jsonrpc": "2.0", "method": "notifications/initialized"},
                           self._session)
            except (OSError, ValueError) as exc:
                raise RelayError(f"Spyglass did not answer: {exc}") from exc
            return self._session

    def _post(self, port: int, message: dict, session: str | None) -> tuple[dict, str | None]:
        """Send one message, again and again while the service refuses it because it is starting."""
        answers: list[tuple[dict, str | None]] = []

        def taken() -> bool:
            try:
                answers.append(self._send(port, message, session))
            except urllib.error.HTTPError as exc:
                starting = _is_starting(exc)
                exc.close()
                if not starting:
                    raise
            return bool(answers)

        if not wait_until(taken, STARTING_WAIT_S):
            raise RelayError("Spyglass is still starting. Try again in a moment.")
        return answers[0]

    def _send(self, port: int, message: dict, session: str | None) -> tuple[dict, str | None]:
        """Send one message once; the answer (empty for a notification) and the session's id."""
        headers = {"Content-Type": "application/json", "MCP-Protocol-Version": PROTOCOL,
                   "Accept": "application/json, text/event-stream"}
        if session:
            headers[SESSION_HEADER] = session
        request = urllib.request.Request(f"http://127.0.0.1:{port}/mcp/", method="POST",
                                         data=json.dumps(message).encode("utf-8"), headers=headers)
        with self._opener.open(request, timeout=CALL_TIMEOUT_S) as response:
            given = response.headers.get(SESSION_HEADER) or session
            if "id" not in message:
                return {}, given
            if "text/event-stream" in response.headers.get("Content-Type", ""):
                return _answer_in_stream(response, message["id"]), given
            return json.loads(response.read()), given


def _is_starting(refusal: urllib.error.HTTPError) -> bool:
    """Whether the service refused a message only because it is still starting."""
    if refusal.code != 503:
        return False
    try:
        return json.loads(refusal.read()).get("status") == "starting"
    except (OSError, ValueError, AttributeError):
        return False


def _answer_in_stream(lines, wanted: object) -> dict:
    """The answer to the request `wanted` in an event stream; progress notes before it are passed
    over. ValueError when the stream ends without it."""
    data: list[str] = []
    for raw in lines:
        line = raw.decode("utf-8").rstrip("\r\n")
        if line.startswith("data:"):
            data.append(line[5:].lstrip())
        elif not line and data:
            message = json.loads("\n".join(data))
            data = []
            if isinstance(message, dict) and message.get("id") == wanted and "method" not in message:
                return message
    raise ValueError("the answer broke off")
