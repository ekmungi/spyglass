"""One shared set of failure reasons: a stored feed error, a feed test, a page check and a built-in's
collection all describe the same cause with the same reason code and the same plain phrase."""

import pytest

from spyglass_service.radar.source_reasons import reason_from_page_code, reason_from_text, reason_phrase


@pytest.mark.parametrize("raw, code", [
    # The keyword table the Following page used before, word for word.
    ("SSLError: certificate verify failed", "certificate"),
    ("ssl handshake failed", "certificate"),
    ("HTTPStatusError: 404 Not Found for url https://x.test/f", "not_found"),
    ("HTTP 410 Gone", "not_found"),
    ("the resource is not found", "not_found"),
    ("HTTP 401 Unauthorized", "refused"),
    ("HTTP 403 Forbidden", "refused"),
    ("ReadTimeout: timed out after 30s", "no_answer"),
    ("ConnectError: [Errno 11001] getaddrinfo failed", "no_answer"),
    ("connection reset by peer", "no_answer"),
    ("network is unreachable", "no_answer"),
    ("no route to host", "no_answer"),
    ("HTTPStatusError: 503 Service Unavailable", "site_error"),
    ("502 Bad Gateway", "site_error"),
    ("internal server error", "site_error"),
    ("ParserError: mismatched tag at line 3", "not_a_feed"),
    ("not a feed", "not_a_feed"),
    ("malformed XML", "not_a_feed"),
    # HTTP statuses on their own.
    ("Client error '429 Too Many Requests'", "refused"),
    ("status 500", "site_error"),
    ("HTTP 599", "site_error"),
    # A certificate failure is a certificate failure even when it also mentions the connection.
    ("SSL: CERTIFICATE_VERIFY_FAILED during connection to x.test", "certificate"),
    # Anything else, and nothing at all.
    ("KeyError: 'secret-token-123'", "other"),
    ("", "other"),
    (None, "other"),
])
def test_reason_table(raw, code) -> None:
    assert reason_from_text(raw) == code


def test_a_number_inside_a_longer_number_is_not_a_status() -> None:
    assert reason_from_text("took 4040 ms and failed oddly") == "other"


@pytest.mark.parametrize("page_code, code", [
    ("no_list", "not_a_feed"),
    ("not_html", "not_a_feed"),
    ("too_large", "not_a_feed"),
    ("blocked", "refused"),
    ("network_error", "no_answer"),
    ("http_error", "site_error"),
    ("private", "other"),
    ("page:blocked", "refused"),
    ("anything", "other"),
    (None, "other"),
])
def test_page_codes_map_to_reasons(page_code, code) -> None:
    assert reason_from_page_code(page_code) == code


@pytest.mark.parametrize("code, phrase", [
    ("no_answer", "the site did not answer"),
    ("site_error", "the site reported an error"),
    ("not_found", "the address was not found"),
    ("refused", "the site refused access"),
    ("certificate", "the site's security certificate could not be checked"),
    ("not_a_feed", "the page did not hold a readable feed"),
    ("other", "something went wrong while reading it"),
])
def test_each_reason_has_its_phrase(code, phrase) -> None:
    assert reason_phrase(code) == phrase
