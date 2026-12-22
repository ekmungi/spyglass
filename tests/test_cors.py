"""No other page may read a reply: the service never sends the headers that would allow it."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spyglass_service.app import create_app
from spyglass_service.config import Settings

OTHERS = ["https://evil.test", "app://obsidian.md", "http://localhost:5173", "http://127.0.0.1:7777"]


@pytest.mark.parametrize("origin", OTHERS)
def test_no_page_is_told_that_it_may_read(tmp_path: Path, origin: str) -> None:
    """The Spyglass page reads its own service without asking; any other page is a stranger."""
    app = create_app(Settings(_env_file=None, data_dir=tmp_path / "data"))
    try:
        client = TestClient(app)
        read = client.get("/api/health", headers={"Origin": origin})
        asked = client.options("/api/cards/1", headers={
            "Origin": origin, "Access-Control-Request-Method": "PATCH"})
    finally:
        app.state.engine.dispose()
    assert asked.status_code == 405
    for reply in (read, asked):
        assert not [name for name in reply.headers if name.startswith("access-control-")]
