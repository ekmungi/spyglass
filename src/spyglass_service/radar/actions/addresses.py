"""The one check of a web address that every action that fetches one makes before it asks the network.

The address guard raises (instead of answering) for some malformed addresses, such as an empty
label, a label over 63 characters or an unclosed bracket. Here that becomes a plain sentence, so each
action can fail in its own normal shape and never with the registry's generic answer.
"""

from spyglass_service.radar import netguard

PRIVATE = "Links to this computer or a private network are not accepted."
INVALID = "That is not a valid web address."


def refusal(url: str) -> str | None:
    """The plain reason an address may not be fetched, or None when it is a public web address."""
    if not well_formed(url):
        return INVALID
    try:
        public = netguard.is_public_url(url)
    except Exception:  # noqa: BLE001 -- the guard raises for malformed addresses; that is a refusal
        return INVALID
    return None if public else PRIVATE


def well_formed(url: str) -> bool:
    """Whether the address parses and its host name is one a resolver could look up.

    A host with an empty label ("a..b") or a label over 63 characters cannot exist; the capture
    path would still keep such a link as a record, so an action refuses it first.
    """
    from urllib.parse import urlsplit

    try:
        host = urlsplit(url).hostname or ""
        host.encode("idna")
    except ValueError:  # includes the idna codec's UnicodeError
        return False
    return bool(host)
