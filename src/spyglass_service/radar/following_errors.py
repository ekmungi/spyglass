"""The errors of the Following functions: each carries one plain sentence the reader can be shown."""


class FollowingError(ValueError):
    """A change to an area, a detail or a source was refused; the message is a plain sentence."""


class SourceNotFound(FollowingError):
    """No source (feed or built-in entry) has the given id."""


class AreaNotFound(FollowingError):
    """No area has the given key."""
