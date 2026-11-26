"""What each of the two resets removes and keeps: the one list that the rest of the package follows.

"Reset my data" removes what Spyglass collected and what the reader set up about themselves and their
sources, and keeps the AI part and the other settings. "Reset everything" also removes the saved
settings, the AI engines the reader added and every key this Spyglass saved in the key store.
A test fails when a table exists that is on neither list, so a new table cannot be added without a
decision about what a reset does to it.
"""

SCOPES = ("data", "everything")

# Tables that both resets empty: stories and their texts, briefs, feeds, the watch list, suggestions,
# the assistants' conversations, proposals, steps and files, the record of changes, and what was filed.
DATA_TABLES = (
    "item", "content", "embedding", "category", "brief", "card", "highlight", "runlog", "inboxrun",
    "inboxentry", "tombstone", "feed", "fetchjob", "claudejob", "chatthread", "chatthreadcard",
    "chatmessage", "domainfetchmethod", "filing_queue", "filing_question", "filing_proposal",
    "assessment", "itemstate", "signal", "itemextra", "readerdoc", "radarbrief", "assistthread",
    "assistmessage", "watchentity", "itementity", "actionlog", "agentmessagedetail", "agentproposal",
)
# Tables that "Reset my data" keeps and "Reset everything" empties: what the AI calls cost, which is
# the AI part's own record and not something the reader set up or collected.
KEPT_BY_DATA_RESET = ("usagecall",)
# The table of named documents (the profile, the engine list, small caches); handled key by key.
DOCUMENT_TABLE = "radardoc"
# The full-text indexes, which hold copies of story texts and chat messages.
SEARCH_INDEXES = ("content_fts", "chat_fts")

# Documents that both resets keep: the highest ids handed out to conversations and proposals, so that a
# screen still showing an old one can never reach a new one that is given the same number.
ID_DOCUMENTS = ("agents:last_conversation_id", "agents:last_proposal_id")
# The document of the AI engines and the custom servers the reader added; "Reset my data" keeps it.
ENGINES_DOCUMENT = "engines"
# The document that says the upgrade step of release 0.70 has run, written again by every reset so
# that the step never gives an emptied folder the profile and sources of an older release.
UPGRADE_DOCUMENT = "upgrade_070"
# Run-log rows that record a one-time step as done. A reset keeps them: without them the step would
# run again at the next start and put back the categories that were removed.
ONE_TIME_MARKERS = ("category_migrate_v1", "publish_day_rebucket_done")

# Files and folders of the data folder that both resets remove, relative to it.
DATA_FILES = ("reader.db", "reader.db-wal", "reader.db-shm", "radar-last-cycle.json")
DATA_FOLDERS = ("media/from_you", "img_cache", "pdf_cache", "import_staging")
# The folder of the files attached to conversations: its subfolders go, the counter of ids handed out stays.
ATTACHMENTS_FOLDER = "agent_attachments"
ATTACHMENTS_COUNTER = ".next_id"
# The file of the settings the reader saved; only "Reset everything" removes it.
SETTINGS_FILE = "settings.json"
# The learned-preferences note, removed only when it is the copy inside the data folder.
PREFERENCES_FILE = "preferences.md"

# The keys named in words, for the line that says a key comes from the environment and so stays.
ENGINE_NAMES = {"openrouter": "The OpenRouter key", "anthropic": "The Anthropic key",
                "openai": "The OpenAI key", "gemini": "The Gemini key"}
CONNECTOR_NAMES = {"slack_bot_token": "The Slack bot token", "slack_app_token": "The Slack app token",
                   "gmail_app_password": "The mail app password", "raindrop_token": "The Raindrop token"}

REMOVED_BY_BOTH = (
    "Your stories and the texts saved with them, your briefs and your reading history",
    "Your profile",
    "Your feeds, the built-in sources and the feed library's own records",
    "Your watch list, the subjects you follow and the suggestions",
    "Every conversation with the assistants, with its steps, proposals and attached files",
    "The files you sent in, and the saved copies of web pictures and PDFs",
    "The record of changes the assistants made",
)
REMOVED_BY_EVERYTHING = (
    "Every setting you changed, including the brief time and the vault",
    "The AI engines, the custom servers you added and the models you chose",
    "The record of what the AI calls cost",
    "Every key that Spyglass saved in this computer's key store",
)
KEPT_BY_BOTH = (
    "Every backup, including the one made just now",
    "The key that your Send to Spyglass button uses",
    "How the pages look (theme, fonts and text size), which your browser remembers",
)
KEPT_BY_DATA = (
    "Your AI engines, their keys and the models you chose",
    "Your connector keys for Slack, mail and Raindrop",
    "The brief time and the other settings",
    "The record of what the AI calls cost",
)
