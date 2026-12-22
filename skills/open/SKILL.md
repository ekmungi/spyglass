---
name: open
description: Use when the user says "open Spyglass", "start Spyglass", "show my Spyglass page", "is Spyglass running" or "Spyglass status", or types the open command of the Spyglass plugin. Starts Spyglass on this computer when needed and opens its page in the browser. Not for reading or filing what Spyglass found (use the spyglass skill).
---

# Open Spyglass

Spyglass runs on this computer and shows a page in the browser. It goes on running when this session
ends.

1. When the user only asks whether it runs, call `spyglass_status` and pass the answer on. Otherwise
   call `open_spyglass`. Both are tools of this plugin's `spyglass` server.
2. Pass on what the tool says, with the address of the page.
3. When it says that Spyglass is being installed, tell the user that this happens once and takes a few
   minutes, and that the page opens when they ask again. Wait only if they ask you to: then call
   `spyglass_status` about once a minute until it runs, and call `open_spyglass`.
4. When it reports a problem, pass on its words, which say what to do. Do not start Spyglass in another
   way, stop another program or delete a file to get past it.

When the session has no `open_spyglass` tool, the plugin's server did not start. The usual reason is
that `uv` is missing: Spyglass needs it to run Python. Tell the user how to install it
(https://docs.astral.sh/uv/) and to start a new session afterwards.
