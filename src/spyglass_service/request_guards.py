"""Guards for endpoints a web page must not be able to call.

Only two kinds of caller are meant to reach this service: the Spyglass page itself, and programs
that are not web pages (the Obsidian plugin, the tray app, Claude Code, a script). Any other page
open in the reader's browser is refused, whether it comes from a website or from another port of
this computer: a page on another local port could otherwise rewrite the profile, add sources and
drive the assistants.

A page can send a "simple" POST without asking first, and it can start any read with a picture
tag; the CORS setting only stops it from reading the reply, and the request still runs. Some
reads write (opening a brief marks it as opened) and others do work. So the service itself
refuses every call to its own addresses, the reads included, unless it passes the one rule below
(`CrossSiteGuard`). Only loading the page and its files stays open, because a link or the import
button must be able to open Spyglass. The endpoints that open a Claude session with text in it,
or change what the linked session sees, also insist on an `application/json` body
(`require_json`).

The one rule (`from_another_page`): a browser marks each request with where it was started, in
headers a page cannot set. `Sec-Fetch-Site` is the newer mark and decides when it is there: the
page itself is "same-origin" and an address the reader typed is "none"; a page on another local
port is "same-site" and any other website "cross-site". A browser too old to send it still sends
`Origin` on a request that changes something, and that must then name this service's own address.
A request with neither mark is taken for a program. That is the one thing the rule cannot tell
apart. A picture tag in a browser too old for the newer mark (before Chrome 76, Firefox 90 and
Safari 16.4) carries neither, so such a browser can still start a read; and a browser old enough
to send a form without `Origin` can also send a request without a JSON body, which reaches the
few addresses that take none. Neither can read the answer, and the addresses that write what a
caller sends insist on JSON or on the strict check.
"""

import re

from fastapi import HTTPException, Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# The one other page address that may call this service and read its replies: the Obsidian app.
# The CORS setting in app.py reads this same value, so the two cannot drift apart.
ALLOWED_ORIGIN = "app://obsidian.md"
# A local address on any port. It no longer opens anything by itself: `origin_allowed` uses it
# only for the browser extension's import, which is protected by its per-install key.
ALLOWED_ORIGIN_REGEX = r"http://(localhost|127\.0\.0\.1)(:[0-9]{1,5})?"
_LOCAL_ORIGIN = re.compile(ALLOWED_ORIGIN_REGEX)
# What `Sec-Fetch-Site` says for the page itself and for an address the reader typed or opened.
_OWN_PAGE_MARKS = frozenset({"same-origin", "none"})

# Methods that are meant to change nothing. A read is still checked when it is a call to the
# service (`_CALL_PREFIXES`); `OPTIONS` is the browser asking first, which CORS answers.
_READ_ONLY_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_CHECKED_READS = frozenset({"GET", "HEAD"})
# Where the service's own addresses live. Everything else is the page and its files.
_CALL_PREFIXES = ("/api/", "/mcp")
REFUSAL = "cross-site request refused"
# (method, exact path) pairs another site may send. The only one is the "Send to Spyglass" bookmark
# button's fallback: a form submitted from the page the reader is reading, so it necessarily comes
# from that page's site. The route only parks the page in a bounded, expiring staging folder and
# redirects to a fixed address on this service; nothing is imported, fetched or changed until the
# reader confirms in Spyglass itself, through routes that stay guarded. The path must match exactly
# (no prefix, no trailing slash), so no other route can borrow the exemption.
#
# The second pair is the "Send to Spyglass" browser extension's import. An extension's requests
# carry a `chrome-extension://` origin, which this guard would refuse. The protection there is the
# per-install key in the `X-Spyglass-Key` header: the route refuses the request without it (a web
# page does not have it, and sending a custom header needs a CORS preflight that this service
# refuses to every page but the Obsidian app's), and it also refuses any web-page origin. The
# third pair is the extension asking whether its key is right, which answers nothing without it.
CROSS_SITE_EXEMPT = frozenset({("POST", "/api/radar/import/stage"), ("POST", "/api/radar/import/direct"),
                               ("GET", "/api/radar/import/direct/check")})


def origin_allowed(origin: str) -> bool:
    """Whether an `Origin` header value names the Obsidian app or a local address on any port.

    The whole value must match: a look-alike such as `http://localhost.evil.example`, the string
    `null` (sent by sandboxed pages) and an empty value are all refused. This is not the rule for
    the service as a whole (`from_another_page` is); only the extension's import asks it, beside
    its key.
    """
    return origin == ALLOWED_ORIGIN or _LOCAL_ORIGIN.fullmatch(origin) is not None


def from_another_page(site: str, origins: list[str], host: str) -> bool:
    """Whether a browser says a request was started by a page other than the Spyglass page itself.

    `site` is the request's `Sec-Fetch-Site` value ("" when there is none; several values joined
    by a comma), `origins` its `Origin` values and `host` its `Host` value, which names this
    service's own address. The newer mark decides when it is there. Without it, every `Origin`
    must be this service's own address; a request with no mark at all is a program, not a page.
    """
    mark = site.strip().lower()
    if mark:
        return mark not in _OWN_PAGE_MARKS
    own = f"http://{host.strip().lower()}"
    return any(origin != own for origin in origins)


def refuse_another_page(request: Request, detail: str = "") -> None:
    """Raise 403 for a request a browser says another page started; for use on a single route.

    The general guard covers every request that changes something. A route that only reads uses
    this when the reading itself does work (it fetches, builds or opens something) or shows what
    the reader set up.
    """
    if from_another_page(",".join(request.headers.getlist("sec-fetch-site")),
                         request.headers.getlist("origin"), request.headers.get("host", "")):
        raise HTTPException(status_code=403, detail=detail or REFUSAL)


def _is_checked(method: str, path: str) -> bool:
    """Whether the guard looks at a request: every one that can change something, and every read
    of the service's own addresses. A read of the page or its files, and `OPTIONS`, are not."""
    if method not in _READ_ONLY_METHODS:
        return True
    return method in _CHECKED_READS and path.startswith(_CALL_PREFIXES)


class CrossSiteGuard:
    """ASGI layer that refuses a call another page started (403).

    Checked are every POST, PUT, PATCH and DELETE, and every GET and HEAD of the service's own
    addresses. The page itself and a program pass (`from_another_page`), and so does the Obsidian
    app's own page address, as before. The routes in `CROSS_SITE_EXEMPT` are let through from any
    site. It is plain ASGI rather than `BaseHTTPMiddleware` so the streaming MCP endpoint is left
    alone.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (scope["type"] == "http" and _is_checked(scope["method"], scope.get("path") or "")
                and (scope["method"], scope.get("path")) not in CROSS_SITE_EXEMPT):
            sent: dict[bytes, list[str]] = {b"origin": [], b"sec-fetch-site": [], b"host": []}
            for name, value in scope["headers"]:
                if name in sent:
                    sent[name].append(value.decode("latin-1"))
            origins = sent[b"origin"]
            obsidian = bool(origins) and all(origin == ALLOWED_ORIGIN for origin in origins)
            if not obsidian and from_another_page(",".join(sent[b"sec-fetch-site"]), origins,
                                                  "".join(sent[b"host"][:1])):
                response = JSONResponse({"detail": REFUSAL}, status_code=403)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def require_json(request: Request) -> None:
    """Refuse a body that is not declared as JSON (415)."""
    content_type = request.headers.get("content-type", "").lower()
    if not content_type.startswith("application/json"):
        raise HTTPException(status_code=415, detail="send the body as application/json")
