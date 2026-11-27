"""What each plug-in is, and how the three connectors are set up (their fields and key guides).

The sentences in `PLUGINS` are the ones the Plugins and tools tab shows. A connector's fields are
named after the setting the collector reads, so that saving a field saves that setting. Secret
fields are kept in the key store; the others are saved the way the Settings page saves them.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class FieldDef:
    """One input of a connector's set-up form."""

    name: str  # the setting's name
    label: str
    secret: bool
    required: bool
    help: str | None = None
    max_length: int = 100


@dataclass(frozen=True)
class PluginDef:
    """A plug-in: its name, what it does, which page uses it, and (for a connector) its form."""

    id: str
    name: str
    summary: str
    used_by: str
    fields: tuple[FieldDef, ...] = ()
    guide: tuple[str, ...] = ()


SLACK_GUIDE = (
    "Make a private channel in Slack for yourself, for example spyglass-links, and copy its "
    "channel ID from the About tab of the channel (it starts with C or G).",
    "Go to https://api.slack.com/apps, press Create New App, choose From scratch, name it "
    "Spyglass and pick your workspace.",
    "Under Socket Mode, turn on Enable Socket Mode, create an app-level token with the "
    "connections:write scope, and copy the token that starts with xapp-.",
    "Under OAuth & Permissions, add the bot scopes channels:history, groups:history and "
    "files:read.",
    "Under Event Subscriptions, turn on Enable Events and add the bot events message.channels "
    "and message.groups.",
    "Press Install to Workspace, allow it, and copy the Bot User OAuth Token that starts with "
    "xoxb-.",
    "In your channel, type /invite @Spyglass and send it.",
    "Paste the two tokens and the channel ID here, press Save, then press Test.",
)

MAIL_GUIDE = (
    "Turn on 2-Step Verification for your Google account at https://myaccount.google.com/security.",
    "Go to https://myaccount.google.com/apppasswords, name the password Spyglass, press Create "
    "and copy the 16 letters that Google shows once. If that page is missing, your account may "
    "be managed by an employer or a school, so use a personal account.",
    "In Gmail, create a filter that applies the label Newsletters to the senders you want to "
    "read, and a second filter on your own address that applies the label Spyglass to links "
    "you mail to yourself.",
    "Enter your Gmail address and the app password here, change the two label names if you "
    "chose other ones, press Save, then press Test.",
)

RAINDROP_GUIDE = (
    "Sign in at https://app.raindrop.io and open Settings, then Integrations.",
    "Under For Developers, press Create new app, name it Spyglass and open it.",
    "Press Create test token and copy the token.",
    "Paste the token here, press Save, then press Test.",
    "Spyglass reads your bookmarks. In the older card view it also moves a bookmark that you "
    "delete into a collection called Processed, so the token needs to be allowed to change "
    "bookmarks, which a test token is.",
)

PLUGINS: tuple[PluginDef, ...] = (
    PluginDef("feed_reader", "Feed reader", "Reads any site that publishes a feed.",
              "Following"),
    PluginDef("web_reader", "Web page reader",
              "Opens a page you give it, reads its text and finds its feed.",
              "the assistants and the reader"),
    PluginDef("file_reader", "File reader", "Reads a PDF or another file you attach.",
              "the assistants"),
    PluginDef("news_search", "News search",
              "Searches the news for the names and subjects on your watch list.",
              "Following, Names and searches"),
    PluginDef(
        "slack", "Slack connector", "Reads the links you post in one Slack channel.",
        "Following, Sent by you",
        fields=(
            FieldDef("slack_bot_token", "Bot token", True, True,
                     "The Bot User OAuth Token. It starts with xoxb-.", 500),
            FieldDef("slack_app_token", "App token", True, False,
                     "Optional. It starts with xapp- and lets a new message arrive within a "
                     "second or two. Without it Spyglass checks the channel once a minute.", 500),
            FieldDef("slack_capture_channel", "Channel ID", False, True,
                     "The ID of your private channel. It starts with C or G.", 40),
        ),
        guide=SLACK_GUIDE),
    PluginDef(
        "mail", "Mail connector", "Reads newsletters and links under a mail label.",
        "Following, Sent by you",
        fields=(
            FieldDef("gmail_address", "Gmail address", False, True, None, 254),
            FieldDef("gmail_app_password", "App password", True, True,
                     "The 16 letters that Google shows once, not your normal password.", 500),
            FieldDef("gmail_newsletter_label", "Newsletter label", False, False,
                     "The Gmail label that marks the newsletters to read.", 100),
            FieldDef("gmail_capture_label", "Capture label", False, False,
                     "The Gmail label for the links you mail to yourself.", 100),
        ),
        guide=MAIL_GUIDE),
    PluginDef(
        "raindrop", "Raindrop connector", "Brings in the pages you bookmark in Raindrop.",
        "Following, Sent by you",
        fields=(FieldDef("raindrop_token", "Access token", True, True,
                         "A test token from your Raindrop settings.", 500),),
        guide=RAINDROP_GUIDE),
    PluginDef("video_transcriber", "Video transcriber",
              "Turns a video into text that Spyglass can read.", "the reader"),
)

BY_ID = {p.id: p for p in PLUGINS}
