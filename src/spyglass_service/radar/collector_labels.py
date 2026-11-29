"""The reader's names for the collectors, shared by the Sources address and the status action.

Kept apart from both so that neither has to import the other (an API module and the actions
would otherwise risk an import cycle).
"""

# Radar collector key -> label shown on the sources screen.
COLLECTOR_LABELS = {
    "news": "News search", "hn": "Hacker News", "hf_papers": "Community papers",
    "pages": "Pages without a feed",
    "gmail": "Email newsletters and links", "slack": "Slack links",
    "watch": "Watch list sweep",
}
# The engine's own collectors, whose RunLog rows are named rss and raindrop.
LEGACY_LABELS = {"rss": "Feeds", "raindrop": "Raindrop bookmarks"}
