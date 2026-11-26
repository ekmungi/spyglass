"""The "Test" button of a plug-in: try the connector's key once and say in one sentence what happened.

Each test reads only (it never posts, sends or changes anything), has a time limit, and answers
`{"ok": bool, "message": str}`. The limit is the clients' own timeout for each request plus a
deadline checked between the steps, so no helper thread is ever left running. One test of a
connector runs at a time; a second is refused. A message never contains a key. The outcomes are:
connected (with what was found), the key was not accepted, the channel or label was not found,
there is no network connection, or the test took too long.
"""

import imaplib
import logging
import threading
import time
from collections.abc import Callable

import httpx
from sqlalchemy import Engine

from spyglass_service.radar.connector_defs import BY_ID
from spyglass_service.radar.connector_secrets import connector_secret
from spyglass_service.radar.egress import api_client, assert_secret_destination
from spyglass_service.radar.plugins import plugin_row

logger = logging.getLogger(__name__)

# The longest a whole test may take, and the limit for each request inside it (seconds).
TEST_SECONDS = 20.0
REQUEST_SECONDS = 8.0
# Tests replace this: an HTTP transport for the web calls.
TRANSPORT: httpx.BaseTransport | None = None
SLACK_AUTH_URL = "https://slack.com/api/auth.test"
SLACK_HISTORY_URL = "https://slack.com/api/conversations.history"
RAINDROP_URL = "https://api.raindrop.io/rest/v1/raindrops/0"
BAD_KEY_CODES = frozenset({"invalid_auth", "not_authed", "token_revoked", "token_expired",
                           "account_inactive", "invalid_token", "not_allowed_token_type"})
NO_CHANNEL_CODES = frozenset({"channel_not_found", "not_in_channel", "is_archived"})

NO_NETWORK = "Spyglass could not reach {0}. Check this computer's internet connection."
TOO_LONG = "The test took too long and was stopped. Try again in a moment."
BUSY = "A test of this connector is already running. Wait for it to finish."

# The connectors whose test is running now; a second test of one of them is refused.
_running: set[str] = set()
_running_lock = threading.Lock()


class CheckBusy(RuntimeError):
    """A test of the same connector is already running; the message is one plain sentence."""


class Deadline:
    """The end of the whole test; `check` raises TimeoutError once it has passed."""

    def __init__(self, seconds: float) -> None:
        """Start counting now."""
        self._end = time.monotonic() + seconds

    def check(self) -> None:
        """Raise TimeoutError when the time is up (called between the steps of a test)."""
        if time.monotonic() > self._end:
            raise TimeoutError("the test ran out of time")


def _plural(count: int, noun: str) -> str:
    """"1 message", "3 messages"."""
    return f"{count} {noun}" + ("" if count == 1 else "s")


def _slack_call(client: httpx.Client, secret: str, url: str, token: str, params: dict) -> dict:
    """GET one Slack Web API method with the bot token; the token may only go to Slack."""
    assert_secret_destination(secret, url)
    response = client.get(url, params=params, headers={"Authorization": f"Bearer {token}"})
    response.raise_for_status()
    payload = response.json()
    return payload if isinstance(payload, dict) else {}


def _slack_code(payload: dict) -> str:
    """Slack's error code, kept to plain lowercase words so it is safe to show."""
    code = str(payload.get("error", "unknown"))
    return code if code.replace("_", "").isalnum() and code.islower() else "unknown"


def check_slack(settings: object, deadline: Deadline) -> tuple[bool, str]:
    """Test the bot token, the channel and (when set) the app token."""
    token = connector_secret(settings, "slack_bot_token")[0]
    channel = str(getattr(settings, "slack_capture_channel", "") or "")
    if not token:
        return False, "Add the bot token first, then test again."
    if not channel:
        return False, "Add the channel ID first, then test again."
    with api_client("slack_bot_token", timeout=REQUEST_SECONDS, transport=TRANSPORT) as client:
        auth = _slack_call(client, "slack_bot_token", SLACK_AUTH_URL, token, {})
        deadline.check()
        if not auth.get("ok"):
            code = _slack_code(auth)
            if code in BAD_KEY_CODES:
                return False, ("Slack did not accept the bot token. Copy the Bot User OAuth "
                               "Token again; it starts with xoxb-.")
            return False, f"Slack refused the bot token ({code.replace('_', ' ')})."
        history = _slack_call(client, "slack_bot_token", SLACK_HISTORY_URL, token,
                              {"channel": channel, "limit": 20})
    deadline.check()
    if not history.get("ok"):
        code = _slack_code(history)
        if code in NO_CHANNEL_CODES:
            return False, ("Slack could not find that channel, or the bot is not in it. Check "
                           "the channel ID and type /invite @Spyglass in the channel.")
        if code == "missing_scope":
            return False, ("The bot is not allowed to read the channel. Add the channels:history "
                           "and groups:history scopes, then reinstall the app.")
        return False, f"Slack refused to read the channel ({code.replace('_', ' ')})."
    count = len(history.get("messages") or [])
    found = (f"Found {_plural(count, 'recent message')} in the channel." if count
             else "The channel has no messages yet.")
    return _slack_live(settings, f"Connected to Slack. {found}", deadline)


def _slack_live(settings: object, connected: str, deadline: Deadline) -> tuple[bool, str]:
    """Add the live-connection result to the sentence for a working bot token."""
    from spyglass_service.radar.sources.slack_socket import SlackLiveError, open_connection_url

    app_token = connector_secret(settings, "slack_app_token")[0]
    if not app_token:
        return True, connected
    try:
        open_connection_url(app_token, transport=TRANSPORT)
        deadline.check()
    except SlackLiveError as exc:
        if exc.fatal:
            return False, ("The bot token works and the channel was found, but Slack did not "
                           "accept the app token. Copy it again; it starts with xapp-.")
        return False, NO_NETWORK.format("Slack")
    return True, f"{connected} The live connection works."


def _imap_connect(settings: object) -> imaplib.IMAP4_SSL:
    """Open an authenticated mail connection; every step of it times out after `REQUEST_SECONDS`.

    The app password may only go to Gmail's mail server; the check runs before connecting.
    """
    from spyglass_service.radar.sources.gmail import IMAP_HOST, IMAP_PORT

    assert_secret_destination("gmail_app_password", f"imaps://{IMAP_HOST}:{IMAP_PORT}/")
    conn = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT, timeout=REQUEST_SECONDS)
    try:
        conn.login(str(getattr(settings, "gmail_address", "")),
                   connector_secret(settings, "gmail_app_password")[0] or "")
    except BaseException:
        try:
            conn.shutdown()
        except (imaplib.IMAP4.error, OSError):
            logger.debug("the mail connection did not close cleanly")
        raise
    return conn


def _label_count(conn: imaplib.IMAP4_SSL, label: str) -> int | None:
    """How many messages a label holds, or None when Gmail has no such label."""
    quoted = '"' + label.replace("\\", "\\\\").replace('"', '\\"') + '"'
    status, data = conn.select(quoted, readonly=True)
    if status != "OK":
        return None
    try:
        return int((data[0] or b"0").decode())
    except (ValueError, AttributeError, IndexError):
        return 0


def check_mail(settings: object, deadline: Deadline) -> tuple[bool, str]:
    """Test the address and app password, then that both labels exist."""
    address = str(getattr(settings, "gmail_address", "") or "")
    password = connector_secret(settings, "gmail_app_password")[0]
    if not address:
        return False, "Add the Gmail address first, then test again."
    if not password:
        return False, "Add the app password first, then test again."
    try:
        conn = _imap_connect(settings)
    except imaplib.IMAP4.error:
        return False, ("Gmail did not accept this address and app password. Use an app "
                       "password from Google, not your normal password.")
    found = []
    try:
        deadline.check()
        for label in (settings.gmail_newsletter_label, settings.gmail_capture_label):  # type: ignore[attr-defined]
            count = _label_count(conn, label)
            deadline.check()
            if count is None:
                return False, (f"Gmail signed in, but there is no label called {label}. "
                               "Create it in Gmail, or change the name here.")
            found.append(f"{_plural(count, 'message')} under {label}")
    finally:
        try:
            conn.logout()
        except (imaplib.IMAP4.error, OSError):
            logger.debug("the mail connection did not close cleanly")
    return True, "Connected to Gmail. Found " + " and ".join(found) + "."


def check_raindrop(settings: object, deadline: Deadline) -> tuple[bool, str]:
    """Test that the token can read the account's bookmarks."""
    token = connector_secret(settings, "raindrop_token")[0]
    if not token:
        return False, "Add the access token first, then test again."
    assert_secret_destination("raindrop_token", RAINDROP_URL)
    with api_client("raindrop_token", timeout=REQUEST_SECONDS, transport=TRANSPORT) as client:
        response = client.get(RAINDROP_URL, params={"perpage": 1},
                              headers={"Authorization": f"Bearer {token}"})
    deadline.check()
    if response.status_code in (401, 403):
        return False, ("Raindrop did not accept this token. Create a new test token and "
                       "paste it again.")
    response.raise_for_status()
    payload = response.json()
    count = payload.get("count") if isinstance(payload, dict) else None
    if isinstance(count, int):
        return True, f"Connected to Raindrop. It holds {_plural(count, 'bookmark')}."
    return True, "Connected to Raindrop."


CHECKS: dict[str, tuple[Callable[[object, Deadline], tuple[bool, str]], str]] = {
    "slack": (check_slack, "Slack"), "mail": (check_mail, "Gmail"),
    "raindrop": (check_raindrop, "Raindrop"),
}


def run_test(engine: Engine, settings: object, plugin_id: str) -> dict:
    """Test a plug-in: a connector's key, or a built-in plug-in's readiness.

    Returns:
        {"ok": bool, "message": str}; one plain sentence, never containing a key.

    Raises:
        CheckBusy: A test of the same connector is already running.
    """
    check = CHECKS.get(plugin_id)
    if check is None:
        row = plugin_row(engine, settings, plugin_id)
        name = BY_ID[plugin_id].name
        if row is not None and row["state"] in ("ready", "failing"):
            return {"ok": True, "message": f"The {name.lower()} is installed and ready."}
        return {"ok": False, "message": f"The {name.lower()} is not installed."}
    function, service = check
    with _running_lock:
        if plugin_id in _running:
            raise CheckBusy(BUSY)
        _running.add(plugin_id)
    try:
        outcome = function(settings, Deadline(TEST_SECONDS))
    except (httpx.TimeoutException, TimeoutError):
        return {"ok": False, "message": TOO_LONG}
    except (httpx.TransportError, OSError):
        return {"ok": False, "message": NO_NETWORK.format(service)}
    except httpx.HTTPStatusError as exc:
        logger.info("the %s test got status %s", plugin_id, exc.response.status_code)
        return {"ok": False, "message": f"{service} answered with an error. Try again in a moment."}
    except Exception as exc:  # noqa: BLE001 -- a test must always answer in a sentence
        logger.warning("the %s test failed: %s", plugin_id, type(exc).__name__)
        return {"ok": False, "message": f"The test could not be completed ({type(exc).__name__})."}
    finally:
        with _running_lock:
            _running.discard(plugin_id)
    return {"ok": outcome[0], "message": outcome[1]}
