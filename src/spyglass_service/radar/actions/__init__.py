"""Actions: the named operations of Spyglass that a built-in assistant agent or an outside AI program may ask for.

Importing this package registers the actions of every page that has them.
"""

from spyglass_service.radar.actions import profile_actions  # noqa: F401 -- registers its actions
