"""The reader's own spelling of a value that had to be in their words, found again in their messages.

When a direct write passes because a value appears whole in one of the reader's messages (compared in
normal form: NFKC, lower case, single spaces), what is stored is the part of the message it matched,
as the reader wrote it, never the model's spelling. A value whose spelling cannot be found again
refuses the call.
"""

import unicodedata

from spyglass_service.radar.agents.naming import normal_text, said_has, said_texts

# The inputs whose value is stored as the reader spelled it, when it had to be in their words. Keys,
# sections and choices from fixed lists are left as the model gave them, since they must match.
SPELLED = frozenset({"name", "label", "query", "aliases", "category", "note", "topic", "statement",
                     "description", "text"})


def _normal_with_positions(message: str) -> tuple[str, str, list[int]]:
    """(message in NFC, its normal form, the position in the first of each character of the second)."""
    text = unicodedata.normalize("NFC", message)
    chars: list[str] = []
    where: list[int] = []
    space = False
    for index, ch in enumerate(text):
        for piece in unicodedata.normalize("NFKC", ch).casefold():
            if piece.isspace():
                space = bool(chars)
                continue
            if space:
                chars.append(" ")
                where.append(index)
                space = False
            chars.append(piece)
            where.append(index)
    return text, "".join(chars), where


def _whole_at(value: str, message: str) -> int:
    """Where `value` first appears in `message` with no letter or digit right around it, or -1."""
    start = message.find(value)
    while start >= 0:
        end = start + len(value)
        before = message[start - 1] if start else " "
        after = message[end] if end < len(message) else " "
        if not before.isalnum() and not after.isalnum():
            return start
        start = message.find(value, start + 1)
    return -1


def reader_spelling(messages: tuple[str, ...], value: str) -> str | None:
    """The part of one of the reader's messages that `value` matched, as the reader wrote it, or None."""
    wanted = normal_text(value)
    if not wanted:
        return None
    for message in messages:
        text, normal, where = _normal_with_positions(message or "")
        start = _whole_at(wanted, normal)
        if start < 0:
            continue
        found = text[where[start]:where[start + len(wanted) - 1] + 1]
        if normal_text(found) == wanted:
            return found
    return None


def _respelled(value: object, messages: tuple[str, ...], said: tuple[str, ...]) -> object:
    """A text in the reader's spelling when it is their words; other values as they are; None to refuse."""
    if not isinstance(value, str) or not said_has(said, value):
        return value
    return reader_spelling(messages, value)


def spelled_args(args: dict, messages: tuple[str, ...]) -> dict | None:
    """The inputs with each text that is the reader's words in the reader's spelling (see SPELLED).

    None when such a text cannot be found again in the reader's own messages; the call is refused.
    """
    said = said_texts(list(messages))
    out = dict(args)
    for key, value in args.items():
        if key not in SPELLED:
            continue
        if isinstance(value, list):
            spelled = [_respelled(v, messages, said) for v in value]
            if any(s is None for s in spelled):
                return None
            out[key] = spelled
        else:
            spelled_one = _respelled(value, messages, said)
            if spelled_one is None:
                return None
            out[key] = spelled_one
    return out
