"""Addresses in an action's inputs, the addresses the reader wrote, and the hosts the reader named.

Once a conversation has seen anything from outside Spyglass, that text may try to make the agent open
an address that carries the reader's data out (`https://site.example/x?d=<the profile>`), even on a
site the reader named. From then on an action may use an address only when it is EXACTLY one the
reader wrote (`addresses_written`) or one Spyglass itself returned in the conversation; addresses
are compared in the spelling `address_key` gives. The hosts the reader named (`hosts_named`) only
decide whether a change on a feed's site needs the reader's click; they never allow an address.
These helpers find the addresses; the loop and the proposal check apply the rule.
"""

import re
from collections.abc import Iterable
from typing import Any
from urllib.parse import urlsplit

from spyglass_service.radar import netguard

# Input names whose whole value is an address, whatever it looks like.
ADDRESS_KEYS = frozenset({"url", "website", "address", "link", "href", "feed_url", "page"})
# An address with a scheme anywhere in a text, or one that starts with "www.".
_WITH_SCHEME = re.compile(r"[a-z][a-z0-9+.\-]*://[^\s\"'<>()\[\]{}]+", re.IGNORECASE)
_WWW = re.compile(r"(?<![\w.])www\.[^\s\"'<>()\[\]{}]+", re.IGNORECASE)
# A host name in the reader's words: labels of letters, digits and dashes, ending in a word of letters.
_HOST_IN_TEXT = re.compile(
    r"(?<![\w.-])((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9])(?![\w-])",
    re.IGNORECASE)
# Punctuation that surrounds an address in the reader's running text and is not taken as part of it.
# It is trimmed only from what the reader wrote, never from an address a model gives.
_AROUND_ADDRESS = "\"'<>()[]{}.,;:!?"
# The longest address a proposal item may hold, and the longest shown detail.
MAX_ADDRESS = 500
MAX_SHOWN = 80
# How deep the inputs are searched; inputs are small, so this only stops a pathological value.
_MAX_DEPTH = 6


def _strings(value: Any, key: str | None, depth: int) -> Iterable[tuple[str | None, str]]:
    """Every text in `value` at any depth, with the name of the input it sits under."""
    if depth > _MAX_DEPTH:
        return
    if isinstance(value, str):
        yield key, value
    elif isinstance(value, dict):
        for name, inner in value.items():
            yield from _strings(inner, str(name).lower(), depth + 1)
    elif isinstance(value, list | tuple):
        for inner in value:
            yield from _strings(inner, key, depth + 1)


def addresses_in(args: Any) -> list[str]:
    """The addresses an action's inputs hold: values of address inputs, and links inside any text."""
    found: list[str] = []
    for key, text in _strings(args, None, 0):
        if key in ADDRESS_KEYS and text.strip():
            found.append(text.strip())
            continue
        found.extend(_WITH_SCHEME.findall(text))
        found.extend(_WWW.findall(text))
    return list(dict.fromkeys(found))


def _with_scheme(address: str) -> str:
    """The address with `https://` in front when it names no scheme."""
    text = address.strip()
    return text if "://" in text else f"https://{text}"


def _normal_host(host: str) -> str:
    """A host in one spelling: lower case, no trailing dot, no leading `www.`."""
    name = host.lower().rstrip(".")
    return name[4:] if name.startswith("www.") else name


def host_of(address: str) -> str | None:
    """The host an address points at, in its normal spelling; None when it names none."""
    try:
        host = urlsplit(_with_scheme(address)).hostname
    except ValueError:
        return None
    if not host or "." not in host or " " in address.strip():
        return None
    return _normal_host(host)


def hosts_named(texts: Iterable[str]) -> frozenset[str]:
    """Every host the reader wrote in `texts`: in links, bare names such as `example.org`, and e-mail addresses."""
    hosts: set[str] = set()
    for text in texts:
        for name in _HOST_IN_TEXT.findall(text or ""):
            hosts.add(_normal_host(name))
    return frozenset(hosts)


def host_allowed(address: str, named: frozenset[str]) -> bool:
    """Whether the address points at a host the reader named (the same host, with or without `www.`)."""
    host = host_of(address)
    return host is not None and host in named


# The one spelling in which addresses are compared exactly (see `netguard.address_key`).
address_key = netguard.address_key


def addresses_written(texts: Iterable[str]) -> frozenset[str]:
    """Every address the reader wrote in `texts`, in the spelling `address_key` gives.

    An address with a scheme, or one that starts with "www.", counts as written, whole, without the
    punctuation of the sentence around it. A bare host such as `example.org` (or the host of an
    e-mail address) counts as the address of its site's root, `https://example.org/`, and nothing
    below it.
    """
    keys: set[str] = set()
    for text in texts:
        text = text or ""
        whole = _WITH_SCHEME.findall(text) + _WWW.findall(text)
        keys.update(address_key(a.strip(_AROUND_ADDRESS)) for a in whole)
        rest = _WWW.sub(" ", _WITH_SCHEME.sub(" ", text))
        keys.update(address_key(f"https://{name}/") for name in _HOST_IN_TEXT.findall(rest))
    return frozenset(keys)


def hosts_of(addresses: Iterable[str]) -> frozenset[str]:
    """The hosts of the addresses, in their normal spelling (an address without a host adds none)."""
    return frozenset(h for h in (host_of(a) for a in addresses) if h)


USERINFO = "The address must not hold a user name or password."
# The port each scheme uses when an address names none; another port is shown in a label.
_DEFAULT_PORTS = {"http": "80", "https": "443"}


def has_userinfo(address: str) -> bool:
    """Whether an address holds a user name or a password (anything before an "@" in its host part)."""
    try:
        parts = urlsplit(_with_scheme(address))
    except ValueError:
        return "@" in address
    return bool(parts.username or parts.password or "@" in parts.netloc)


def address_problem(address: str) -> str | None:
    """Why an address may not be offered in a proposal, or None when it is a public web address.

    Refused: longer than 500 characters, a user name or password in it, a scheme other than http and
    https, and any address the public-address check refuses (this computer, a private network).
    """
    if len(address) > MAX_ADDRESS:
        return "the address is too long"
    if has_userinfo(address):
        return USERINFO
    full = _with_scheme(address)
    try:
        parts = urlsplit(full)
    except ValueError:
        return "the address cannot be read"
    if parts.scheme.lower() not in ("http", "https"):
        return "the address is not a web address"
    try:
        public = netguard.is_public_url(full)
    except Exception:  # noqa: BLE001 -- the guard raises for some malformed addresses: a refusal
        public = False
    return None if public else "the address is not a public web address"


def _ascii_host(host: str) -> str:
    """An international host name in its ASCII form (punycode), as the network sees it."""
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return host.encode("ascii", "backslashreplace").decode("ascii")


def _host_and_port(scheme: str, netloc: str) -> str:
    """The host part in lower case and ASCII form, with a port that is not the scheme's default."""
    hostport = netloc.rsplit("@", 1)[-1].lower()
    name, colon, port = hostport.rpartition(":")
    if colon and "]" not in port and port.isdigit():
        host = f"{_ascii_host(name)}:{port}"
    else:
        host = _ascii_host(hostport)
    name, colon, port = host.rpartition(":")
    if colon and "]" not in port and port == _DEFAULT_PORTS.get(scheme):
        host = name
    return host.rstrip(".") if ":" not in host else host


def shown_address(addresses: list[str], limit: int | None = MAX_SHOWN, *,
                  full: bool = False) -> str:
    """Host (with a port that is not the default) and path of the addresses, cut to `limit`.

    With `full`, also the scheme when it is not https, the query and the fragment, so a label shows
    everything that opening the address sends. `limit` None means not cut.
    """
    shown = []
    for address in addresses:
        try:
            parts = urlsplit(_with_scheme(address))
        except ValueError:
            continue
        scheme = parts.scheme.lower()
        host = _host_and_port(scheme, parts.netloc)
        path = parts.path if parts.path not in ("", "/") else ""
        lead = rest = ""
        if full:
            lead = "" if scheme == "https" else f"{scheme}://"
            rest = (f"?{parts.query}" if parts.query else "") + (
                f"#{parts.fragment}" if parts.fragment else "")
        shown.append(f"{lead}{host}{path}{rest}")
    joined = " | ".join(s for s in shown if s)
    return joined if limit is None else joined[:limit]
