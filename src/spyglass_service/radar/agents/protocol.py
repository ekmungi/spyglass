"""The marked block in a page agent's reply: how it is found, removed from the words and read.

A reply is plain text with at most one fenced block labelled `spyglass-action`. The block holds JSON,
either `{"actions": [{"name": ..., "args": {...}}]}` or `{"proposal": {"intro": ..., "groups": [...],
"button": ...}}`. Every engine can write text, which is why the block is text and not a tool call.

`BlockFilter` removes blocks from a reply while it streams, so the reader never sees one;
`parse_reply` uses the same filter, so the stored words always equal the streamed words.
"""

import json
import unicodedata
from dataclasses import dataclass, field
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

# The opening of a block; the block ends at the next three backticks.
MARKER = "```spyglass-action"
CLOSE = "```"
# The most actions one block may ask for, and the most items one proposal may hold. Forty actions let
# the Following assistant look up a handful of sites for each of several areas in its first reply,
# the only reply in which it may choose addresses itself.
MAX_CALLS = 40
MAX_ITEMS = 60
# The most further values an item may offer for one input, and the longest of them.
MAX_OPTIONS = 20
_Option = Annotated[str, StringConstraints(min_length=1, max_length=200)]
# A block longer than this is not read (a sane block is a few kilobytes).
MAX_BLOCK_CHARS = 100_000
# Characters no input may hold: they are invisible or reorder text, so they could carry data past
# a chip or past the reader's eye. Format (Cf), private use (Co), unassigned (Cn), surrogates (Cs),
# control characters (Cc, every one but the ordinary space, which is not a control character) and
# line or paragraph separators; variation selectors are listed by range below.
_HIDDEN_CATEGORIES = frozenset({"Cf", "Co", "Cn", "Cs", "Cc", "Zl", "Zp"})
_VARIATION_SELECTORS = ((0xFE00, 0xFE0F), (0xE0100, 0xE01EF), (0x180B, 0x180F))
# Characters that show nothing but are classed as letters, marks or symbols: the combining grapheme
# joiner, the Hangul fillers, two Khmer inherent vowels and the blank Braille pattern.
_INVISIBLE_POINTS = frozenset({0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x2800, 0x3164, 0xFFA0})
HIDDEN_INPUT = ("An input of the block holds an invisible or control character, which inputs may not "
                "hold. Write every input in plain visible characters.")


@dataclass(frozen=True)
class ActionCall:
    """One action the model asked for: its name and its inputs."""

    name: str
    args: dict


@dataclass(frozen=True)
class ProposalItem:
    """One choice of a proposal, with the action and the inputs that choosing it would run."""

    label: str
    action: str
    args: dict
    selected: bool = True
    detail: str | None = None
    # Further values the reader may switch on, by the input's name (an area's further details).
    options: dict | None = None


@dataclass(frozen=True)
class ProposalGroup:
    """A labelled group of choices."""

    label: str
    items: tuple[ProposalItem, ...]


@dataclass(frozen=True)
class Proposal:
    """A proposal as the model offered it, before Spyglass checks its items."""

    intro: str
    groups: tuple[ProposalGroup, ...]
    button: str


@dataclass(frozen=True)
class ParsedReply:
    """A reply read: the words without the block, and the calls or the proposal, or an error."""

    text: str
    calls: list[ActionCall] = field(default_factory=list)
    proposal: Proposal | None = None
    error: str | None = None


class _Strict(BaseModel):
    """Base of the block's shapes: an unknown key is an error."""

    model_config = ConfigDict(extra="forbid")


class _Call(_Strict):
    name: str = Field(min_length=1, max_length=80)
    args: dict[str, Any] = Field(default_factory=dict)


class _Item(_Strict):
    label: str = Field(min_length=1, max_length=300)
    detail: str | None = Field(default=None, max_length=500)
    selected: bool = True
    action: str = Field(min_length=1, max_length=80)
    args: dict[str, Any] = Field(default_factory=dict)
    options: dict[str, Annotated[list[_Option], Field(max_length=MAX_OPTIONS)]] | None = Field(
        default=None, max_length=4)


class _Group(_Strict):
    label: str = Field(max_length=200)
    items: list[_Item] = Field(max_length=MAX_ITEMS)


class _Proposal(_Strict):
    intro: str = Field(default="", max_length=2000)
    groups: list[_Group] = Field(min_length=1, max_length=MAX_ITEMS)
    button: str = Field(min_length=1, max_length=80)


class _Block(_Strict):
    actions: list[_Call] | None = None
    proposal: _Proposal | None = None


class BlockFilter:
    """Remove `spyglass-action` blocks from text that arrives in pieces.

    `feed` returns the text that is safe to show now; a piece that could be the start of a block is
    held back until it is clear. `finish` returns what is left. The blocks found are in `blocks`, and
    `unclosed` is true when the text ended inside a block.
    """

    def __init__(self) -> None:
        """Start outside a block with nothing held back."""
        self._buffer = ""
        self._in_block = False
        self.blocks: list[str] = []
        self.unclosed = False

    def feed(self, chunk: str) -> str:
        """Take the next piece of the reply; return the text that can be shown."""
        self._buffer += chunk
        shown: list[str] = []
        while True:
            if self._in_block:
                end = self._buffer.find(CLOSE)
                if end < 0:
                    return "".join(shown)
                self.blocks.append(self._buffer[:end])
                self._buffer = self._buffer[end + len(CLOSE):]
                self._in_block = False
                continue
            start = self._buffer.find(MARKER)
            if start >= 0:
                shown.append(self._buffer[:start])
                self._buffer = self._buffer[start + len(MARKER):]
                self._in_block = True
                continue
            keep = _partial_marker(self._buffer)
            shown.append(self._buffer[:len(self._buffer) - keep])
            self._buffer = self._buffer[len(self._buffer) - keep:]
            return "".join(shown)

    def finish(self) -> str:
        """The rest of the text once the reply has ended; an unclosed block is never shown."""
        rest, self._buffer = self._buffer, ""
        if self._in_block:
            self.unclosed = True
            self.blocks.append(rest)
            return ""
        return rest


def _partial_marker(text: str) -> int:
    """The length of the longest end of `text` that could be the start of the marker."""
    for size in range(min(len(text), len(MARKER) - 1), 0, -1):
        if MARKER.startswith(text[-size:]):
            return size
    return 0


def split_blocks(text: str) -> tuple[str, list[str], bool]:
    """The words of a whole reply without its blocks, the blocks' contents, and whether one was left open."""
    stream = BlockFilter()
    words = stream.feed(text) + stream.finish()
    return words, stream.blocks, stream.unclosed


def _hidden_char(ch: str) -> bool:
    """Whether a character is invisible, reorders text, or is a control character.

    Every space but the ordinary one counts too: the kinds of space look alike, so a choice among
    them could carry data past the reader's eye.
    """
    point = ord(ch)
    category = unicodedata.category(ch)
    return (category in _HIDDEN_CATEGORIES
            or (category == "Zs" and ch != " ")
            or point in _INVISIBLE_POINTS
            or any(low <= point <= high for low, high in _VARIATION_SELECTORS))


def holds_hidden(value: Any, depth: int = 0) -> bool:
    """Whether any text in an input value, at any depth and in any key, holds a hidden character."""
    if depth > 8:
        return True
    if isinstance(value, str):
        return any(_hidden_char(ch) for ch in value)
    if isinstance(value, dict):
        return any(holds_hidden(k, depth + 1) or holds_hidden(v, depth + 1) for k, v in value.items())
    if isinstance(value, list | tuple):
        return any(holds_hidden(v, depth + 1) for v in value)
    return False


def _proposal(model: _Proposal) -> Proposal:
    """The checked shape as plain frozen data."""
    groups = tuple(ProposalGroup(g.label, tuple(
        ProposalItem(label=i.label, action=i.action, args=dict(i.args), selected=i.selected,
                     detail=i.detail, options=dict(i.options) if i.options else None)
        for i in g.items)) for g in model.groups)
    return Proposal(intro=model.intro, groups=groups, button=model.button)


def _read_block(body: str) -> tuple[list[ActionCall], Proposal | None, str | None]:
    """The calls or the proposal in one block's text, or a plain error sentence."""
    if len(body) > MAX_BLOCK_CHARS:
        return [], None, "The action block is too long."
    try:
        data = json.loads(body)
    except ValueError:
        return [], None, "The action block is not valid JSON."
    if not isinstance(data, dict) or len(data) != 1:
        return [], None, 'The action block must hold exactly one key, "actions" or "proposal".'
    try:
        block = _Block.model_validate(data)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first.get("loc", ()))[:80]
        return [], None, f"The action block is not in the right form at {where}: {first.get('msg')}."
    if block.actions is not None:
        if len(block.actions) > MAX_CALLS:
            return [], None, f"A block may ask for at most {MAX_CALLS} actions."
        if any(holds_hidden(c.args) or holds_hidden(c.name) for c in block.actions):
            return [], None, HIDDEN_INPUT
        return [ActionCall(c.name, dict(c.args)) for c in block.actions], None, None
    if block.proposal is None:
        return [], None, 'The action block must hold "actions" or "proposal".'
    if sum(len(g.items) for g in block.proposal.groups) > MAX_ITEMS:
        return [], None, f"A proposal may hold at most {MAX_ITEMS} items."
    if any(holds_hidden(i.args) or holds_hidden(i.action) or holds_hidden(i.options or {})
           for g in block.proposal.groups for i in g.items):
        return [], None, HIDDEN_INPUT
    return [], _proposal(block.proposal), None


def parse_reply(text: str) -> ParsedReply:
    """Read a whole reply: its words without the block, and the calls or the proposal it holds.

    Broken JSON, two blocks, an unclosed block, an unknown key, more than 40 calls or more than 60
    items give `error` and neither calls nor a proposal.
    """
    words, blocks, unclosed = split_blocks(text or "")
    words = words.strip()
    if unclosed:
        return ParsedReply(words, error="The action block was not closed with three backticks.")
    if len(blocks) > 1:
        return ParsedReply(words, error="A reply may hold only one action block.")
    if not blocks:
        return ParsedReply(words)
    calls, proposal, error = _read_block(blocks[0].strip())
    if error:
        return ParsedReply(words, error=error)
    return ParsedReply(words, calls=calls, proposal=proposal)
