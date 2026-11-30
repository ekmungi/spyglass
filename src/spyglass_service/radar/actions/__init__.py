"""Actions: the named operations of Spyglass that a built-in assistant agent or an outside AI program may ask for.

Importing this package registers the actions of every page that has them.
"""

from spyglass_service.radar.actions import (  # noqa: F401 -- each module registers its actions
    area_actions,
    feed_actions,
    profile_actions,
    reading_actions,
    repair_actions,
    settings_actions,
    sources_actions,
    status_actions,
    story_actions,
    tie_actions,
    watch_actions,
)
