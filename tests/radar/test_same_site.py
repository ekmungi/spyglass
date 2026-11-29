"""The dependency for reads that do work: a request another page started is refused; others pass."""

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from spyglass_service.radar.api.same_site import refuse_cross_site


def make_client() -> TestClient:
    """A tiny app with one guarded read endpoint."""
    app = FastAPI()

    @app.get("/thing", dependencies=[Depends(refuse_cross_site)])
    def thing() -> dict:
        """A side-effecting read, standing in for the reader and PDF endpoints."""
        return {"ok": True}

    return TestClient(app)


def test_cross_site_requests_are_refused() -> None:
    response = make_client().get("/thing", headers={"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 403 and "cross-site" in response.json()["detail"]


def test_the_header_value_is_compared_case_insensitively() -> None:
    assert make_client().get("/thing", headers={"Sec-Fetch-Site": "Cross-Site"}).status_code == 403


@pytest.mark.parametrize("value", ["same-origin", "none"])
def test_the_page_itself_and_typed_in_requests_pass(value: str) -> None:
    assert make_client().get("/thing", headers={"Sec-Fetch-Site": value}).status_code == 200


def test_a_page_on_another_port_of_this_computer_is_refused() -> None:
    # A browser marks such a page "same-site": the same computer name, another port.
    assert make_client().get("/thing", headers={"Sec-Fetch-Site": "same-site"}).status_code == 403


def test_an_old_browser_is_judged_by_the_address_of_the_page() -> None:
    client = make_client()
    assert client.get("/thing", headers={"Origin": "http://localhost:8080"}).status_code == 403
    assert client.get("/thing", headers={"Origin": "http://testserver"}).status_code == 200


def test_a_request_without_the_header_passes_for_scripts_and_tools() -> None:
    assert make_client().get("/thing").status_code == 200
