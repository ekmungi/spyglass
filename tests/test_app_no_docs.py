"""The service serves no automatic developer documentation.

FastAPI builds two documentation pages and a machine-readable list of every address unless
told otherwise. The two pages load their scripts from an outside network, and such a script
would count as the Spyglass page itself, so all three addresses are switched off.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spyglass_service.app import create_app
from spyglass_service.config import Settings

DOCUMENTATION_ADDRESSES = ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect")


def make_settings(tmp_path: Path) -> Settings:
    """Settings pointing all writable paths into the test's temp directory."""
    return Settings(_env_file=None, data_dir=tmp_path / "data")


@pytest.mark.parametrize("address", DOCUMENTATION_ADDRESSES)
def test_a_documentation_address_is_not_served(tmp_path: Path, address: str) -> None:
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        response = client.get(address)
    assert response.status_code == 404
    assert "swagger" not in response.text.lower() and "redoc" not in response.text.lower()


def test_the_service_builds_no_list_of_its_addresses(tmp_path: Path) -> None:
    app = create_app(make_settings(tmp_path))
    assert (app.docs_url, app.redoc_url, app.openapi_url) == (None, None, None)


def test_the_service_still_answers_its_own_addresses(tmp_path: Path) -> None:
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
