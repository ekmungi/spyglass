"""Says that the local AI model cannot be loaded, which turns search by meaning off.

The embedding library is part of every installation, so this happens only when the installation is
damaged. Everything else in Spyglass goes on working.
"""

_MESSAGE = ("The local AI model could not be loaded, so search by meaning and similar items are off. "
            "To install Spyglass again, stop it, delete the folder .spyglass\\program in your user "
            "folder, and open it from Claude Code or Codex.")


class LocalModelMissing(RuntimeError):
    """Raised when something has to be embedded but the embedding library cannot be loaded."""

    def __init__(self, message: str = "") -> None:
        """Default to the sentence the interface shows."""
        super().__init__(message or _MESSAGE)
