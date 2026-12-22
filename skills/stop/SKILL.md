---
name: stop
description: Use when the user says "stop Spyglass", "quit Spyglass", "close Spyglass" or "shut Spyglass down", or types the stop command of the Spyglass plugin. Stops the Spyglass that runs on this computer in the orderly way. Not for closing the page alone, which needs no command.
---

# Stop Spyglass

1. Call `stop_spyglass`, a tool of this plugin's `spyglass` server.
2. Pass on what it says. While Spyglass is stopped it collects nothing. It starts again when the user
   opens it, or when a session uses one of its tools.
3. When it says that Spyglass did not stop, pass that on. Never end its process yourself: that can cut
   off a write to the reader's data.
