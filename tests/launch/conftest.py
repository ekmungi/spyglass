"""A small web server that stands for whatever answers on Spyglass's port."""

import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from spyglass_service.launch.settings_file import HOME_VAR


class Web:
    """The port, what each path answers, and what was asked.

    An answer is (status, body) or (status, body, headers), or a function that takes the
    request's body and headers and returns one of these.
    """

    def __init__(self, port: int) -> None:
        self.port = port
        self.answers: dict = {}
        self.seen: list[tuple] = []


@pytest.fixture(autouse=True)
def _usual_home(monkeypatch) -> None:
    """Each test begins without a named home folder, and one that a test names ends with it."""
    monkeypatch.setenv(HOME_VAR, "to be restored")
    monkeypatch.delenv(HOME_VAR)


@pytest.fixture
def web() -> Iterator[Web]:
    """A server on a free port of this computer, stopped after the test."""

    class Handler(BaseHTTPRequestHandler):
        def _answer(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8")
            known.seen.append((self.command, self.path, dict(self.headers), body))
            answer = known.answers.get(self.path, (404, "{}"))
            answer = answer(body, self.headers) if callable(answer) else answer
            status, text, headers = (*answer, {})[:3]
            self.send_response(status)
            for name, value in {"Content-Length": str(len(text.encode("utf-8"))), **headers}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(text.encode("utf-8"))

        do_GET = do_POST = _answer  # noqa: N815 -- the names the server class looks for

        def log_message(self, *args) -> None:
            """Keep the test output quiet."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    known = Web(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    yield known
    server.shutdown()
    server.server_close()
    thread.join(5)


@pytest.fixture
def free_port() -> int:
    """A port of this computer on which nothing listens."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]
