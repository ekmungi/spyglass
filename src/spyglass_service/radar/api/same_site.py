"""A dependency that refuses browser requests started by any page but the Spyglass page itself.

`CrossSiteGuard` only looks at requests that change something. A few reads here are not free:
opening a reader document builds it (a network fetch plus a database write), and the PDF
endpoint downloads up to 40 MB. Another page could trigger either with an `<img>` tag. So these
endpoints apply the service's one rule to a read as well (`request_guards.from_another_page`):
a page on another website and a page on another port of this computer are both refused, and a
request with no browser mark (a script, the Obsidian plugin) passes.

Attach it per route: `@router.get("/x", dependencies=[Depends(refuse_cross_site)])`.
"""

from fastapi import Request

from spyglass_service.request_guards import REFUSAL, refuse_another_page

__all__ = ["REFUSAL", "refuse_cross_site"]


def refuse_cross_site(request: Request) -> None:
    """Raise 403 when the browser says the request was started by another page."""
    refuse_another_page(request, REFUSAL)
