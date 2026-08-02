"""A deterministic block scanner for Markdown.

Not a CommonMark implementation, and deliberately not one. Claim extraction
needs to know four things about a document: where code is fenced, what the
headings say, which lines form a table, and where the inline code spans are.
Everything else is prose that no rule in this layer reads.

The subset is chosen so that what is *not* handled degrades into a missing
claim rather than a wrong one:

* **Indented code blocks are not recognised.** They are indistinguishable from
  list continuation without a full parser, and a misread fence would let example
  code be read as prose. An indented block simply contains no code spans, so no
  rule fires on it.
* **Setext headings are not recognised.** A heading only ever supplies a
  *subject* to a rule that would otherwise decline; missing one costs coverage,
  never correctness.
* **Inline code spans are matched within a line.** A span wrapped across a line
  break is not read, which is the same trade.

Fenced content is never scanned for prose. That is the one property this module
exists to guarantee: a sentence inside an example is not documentation about the
example.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from veritas.core.models.documents import Document

__all__ = [
    "PYTHON_INFO_STRINGS",
    "Block",
    "BlockKind",
    "CodeSpan",
    "TableRow",
    "code_spans",
    "scan",
    "table_rows",
]

#: Fence info strings whose contents are Python. ``pycon`` and ``python-repl``
#: hold doctest sessions, which are stripped of their prompts before parsing.
PYTHON_INFO_STRINGS: Final[frozenset[str]] = frozenset(
    {"python", "py", "python3", "pycon", "python-repl"}
)

_MAX_HEADING_LEVEL: Final = 6
_MIN_FENCE_LENGTH: Final = 3
_QUOTE_PREFIX: Final = ">"
_INDENT_LIMIT: Final = 3
_LIST_BULLETS: Final[frozenset[str]] = frozenset({"-", "*", "+"})
_TABLE_DELIMITER_CHARS: Final[frozenset[str]] = frozenset("|:- \t")
_CELL_SEPARATOR: Final = "|"


class BlockKind(StrEnum):
    """What a run of lines is."""

    #: An ATX heading, ``# Title``.
    HEADING = "heading"
    #: A run of prose lines.
    PARAGRAPH = "paragraph"
    #: One list item and its continuation lines.
    LIST_ITEM = "list_item"
    #: A GFM pipe table, header row included.
    TABLE = "table"
    #: A fenced code block. Its lines are the content, not the fences.
    CODE = "code"


@dataclass(frozen=True, slots=True)
class CodeSpan:
    """One inline ``code`` span and the document line it was written on."""

    text: str
    line: int


@dataclass(frozen=True, slots=True)
class TableRow:
    """One row of a pipe table, split into trimmed cells."""

    cells: tuple[str, ...]
    line: int


@dataclass(frozen=True, slots=True)
class Block:
    """A run of lines with one syntactic role.

    Attributes:
        kind: What the run is.
        lines: The content lines. For a fenced block these exclude the fences.
        start_line: Document-relative line the block starts on, fences included.
        end_line: Document-relative line the block ends on.
        content_start_line: Document-relative line of ``lines[0]``.
        info: Lower-cased first word of a fence's info string.
        level: Heading level, or zero.
    """

    kind: BlockKind
    lines: tuple[str, ...]
    start_line: int
    end_line: int
    content_start_line: int
    info: str = ""
    level: int = 0

    @property
    def text(self) -> str:
        """The content lines joined back together."""
        return "\n".join(self.lines)

    @property
    def is_python(self) -> bool:
        """Whether this is a fenced block holding Python."""
        return self.kind is BlockKind.CODE and self.info in PYTHON_INFO_STRINGS

    def numbered(self) -> Iterator[tuple[int, str]]:
        """Yield ``(document line number, text)`` for each content line."""
        for offset, line in enumerate(self.lines):
            yield self.content_start_line + offset, line

    def spans(self) -> tuple[CodeSpan, ...]:
        """Return every inline code span in the block, in reading order.

        Always empty for a fenced block: its content is code, and reading a
        backtick inside it as markup would invent a reference the author never
        made.
        """
        if self.kind is BlockKind.CODE:
            return ()
        found: list[CodeSpan] = []
        for number, line in self.numbered():
            found.extend(code_spans(line, number))
        return tuple(found)


def scan(document: Document) -> tuple[Block, ...]:
    """Return the blocks ``document`` is made of, in source order."""
    return _Scanner(document.lines).run()


def code_spans(line: str, number: int) -> tuple[CodeSpan, ...]:
    """Return the inline code spans on one line.

    Backtick runs are matched by length, as CommonMark requires: a span opened
    with two backticks closes on the next run of exactly two, so `` `a` `` can be
    written inside it.
    """
    found: list[CodeSpan] = []
    position = 0
    while position < len(line):
        if line[position] != "`":
            position += 1
            continue
        opener = _run_length(line, position)
        content_start = position + opener
        closer = _find_run(line, content_start, opener)
        if closer is None:
            position = content_start
            continue
        found.append(CodeSpan(text=_trim_span(line[content_start:closer]), line=number))
        position = closer + opener
    return tuple(found)


def table_rows(block: Block) -> tuple[TableRow, ...]:
    """Return a table's rows, delimiter row removed and cells trimmed."""
    if block.kind is not BlockKind.TABLE:
        return ()
    return tuple(
        TableRow(cells=_cells(line), line=number)
        for number, line in block.numbered()
        if not _is_delimiter_row(line)
    )


class _Scanner:
    """One pass over a document's lines.

    A class rather than a closure-heavy function because the buffered state -
    the paragraph or list item being accumulated - is read and reset from four
    places, and threading it through arguments obscured which branch flushed it.
    """

    def __init__(self, lines: tuple[str, ...]) -> None:
        self._lines = lines
        self._blocks: list[Block] = []
        self._buffer: list[str] = []
        self._buffer_start = 0
        self._buffer_kind = BlockKind.PARAGRAPH

    def run(self) -> tuple[Block, ...]:
        """Return every block in the document."""
        index = 0
        while index < len(self._lines):
            index = self._step(index)
        self._flush()
        return tuple(self._blocks)

    def _step(self, index: int) -> int:
        """Consume the block starting at ``index`` and return the next index."""
        line = _strip_quotes(self._lines[index])
        number = index + 1

        fence = _fence(line)
        if fence is not None:
            self._flush()
            return self._read_fence(index, number, fence)

        if not line.strip():
            self._flush()
            return index + 1

        heading = _heading(line)
        if heading is not None:
            self._flush()
            level, text = heading
            self._blocks.append(
                Block(
                    kind=BlockKind.HEADING,
                    lines=(text,),
                    start_line=number,
                    end_line=number,
                    content_start_line=number,
                    level=level,
                )
            )
            return index + 1

        if self._starts_table(index):
            self._flush()
            return self._read_table(index, number)

        if _is_list_marker(line):
            self._flush()
            self._buffer_kind = BlockKind.LIST_ITEM

        self._append(line, number)
        return index + 1

    def _read_fence(self, index: int, number: int, fence: _Fence) -> int:
        """Consume a fenced block and return the index after its closing fence."""
        content: list[str] = []
        cursor = index + 1
        while cursor < len(self._lines):
            if _closes(_strip_quotes(self._lines[cursor]), fence):
                break
            content.append(self._lines[cursor])
            cursor += 1
        # An unterminated fence runs to the end of the document, which is what
        # every renderer does with one. Treating it as prose instead would let
        # example code be read as documentation.
        end = cursor if cursor < len(self._lines) else cursor - 1
        self._blocks.append(
            Block(
                kind=BlockKind.CODE,
                lines=tuple(content),
                start_line=number,
                end_line=end + 1,
                content_start_line=number + 1,
                info=fence.info,
            )
        )
        return cursor + 1

    def _read_table(self, index: int, number: int) -> int:
        """Consume a pipe table and return the index after its last row."""
        cursor = index
        rows: list[str] = []
        while cursor < len(self._lines):
            line = _strip_quotes(self._lines[cursor])
            if not line.strip() or _CELL_SEPARATOR not in line:
                break
            rows.append(line)
            cursor += 1
        self._blocks.append(
            Block(
                kind=BlockKind.TABLE,
                lines=tuple(rows),
                start_line=number,
                end_line=number + len(rows) - 1,
                content_start_line=number,
            )
        )
        return cursor

    def _starts_table(self, index: int) -> bool:
        """Whether a header row and its delimiter row begin here."""
        if _CELL_SEPARATOR not in self._lines[index]:
            return False
        following = index + 1
        return following < len(self._lines) and _is_delimiter_row(self._lines[following])

    def _append(self, line: str, number: int) -> None:
        """Add a line to the buffered paragraph or list item."""
        if not self._buffer:
            self._buffer_start = number
        self._buffer.append(line)

    def _flush(self) -> None:
        """Emit the buffered block, if there is one."""
        if not self._buffer:
            self._buffer_kind = BlockKind.PARAGRAPH
            return
        self._blocks.append(
            Block(
                kind=self._buffer_kind,
                lines=tuple(self._buffer),
                start_line=self._buffer_start,
                end_line=self._buffer_start + len(self._buffer) - 1,
                content_start_line=self._buffer_start,
            )
        )
        self._buffer = []
        self._buffer_kind = BlockKind.PARAGRAPH


@dataclass(frozen=True, slots=True)
class _Fence:
    """An opening code fence."""

    character: str
    length: int
    info: str


def _fence(line: str) -> _Fence | None:
    """Return the fence ``line`` opens, or ``None``."""
    stripped = line.lstrip(" ")
    if len(line) - len(stripped) > _INDENT_LIMIT or not stripped:
        return None
    character = stripped[0]
    if character not in {"`", "~"}:
        return None
    length = _run_length(stripped, 0, character=character)
    if length < _MIN_FENCE_LENGTH:
        return None
    info = stripped[length:].strip()
    # A backtick inside a backtick fence's info string is not an info string at
    # all; CommonMark forbids it so that inline spans stay unambiguous.
    if character == "`" and "`" in info:
        return None
    return _Fence(character=character, length=length, info=info.split()[0].lower() if info else "")


def _closes(line: str, fence: _Fence) -> bool:
    """Whether ``line`` closes ``fence``."""
    stripped = line.strip()
    if not stripped or stripped[0] != fence.character:
        return False
    length = _run_length(stripped, 0, character=fence.character)
    return length >= fence.length and not stripped[length:].strip()


def _heading(line: str) -> tuple[int, str] | None:
    """Return the ``(level, text)`` of an ATX heading, or ``None``."""
    stripped = line.lstrip(" ")
    if len(line) - len(stripped) > _INDENT_LIMIT or not stripped.startswith("#"):
        return None
    level = _run_length(stripped, 0, character="#")
    if level > _MAX_HEADING_LEVEL:
        return None
    remainder = stripped[level:]
    if remainder and not remainder[0].isspace():
        return None
    return (level, remainder.strip().rstrip("#").strip())


def _is_list_marker(line: str) -> bool:
    """Whether ``line`` opens a list item."""
    stripped = line.lstrip(" ")
    if len(line) - len(stripped) > _INDENT_LIMIT or not stripped:
        return False
    if stripped[0] in _LIST_BULLETS:
        return len(stripped) == 1 or stripped[1].isspace()
    digits = 0
    while digits < len(stripped) and stripped[digits].isdigit():
        digits += 1
    if not digits or digits >= len(stripped) or stripped[digits] not in {".", ")"}:
        return False
    return digits + 1 == len(stripped) or stripped[digits + 1].isspace()


def _is_delimiter_row(line: str) -> bool:
    """Whether ``line`` is a table's ``---|---`` separator."""
    stripped = line.strip()
    if "-" not in stripped or _CELL_SEPARATOR not in stripped:
        return False
    return all(character in _TABLE_DELIMITER_CHARS for character in stripped)


def _cells(line: str) -> tuple[str, ...]:
    """Split one table row into trimmed cells."""
    stripped = line.strip()
    if stripped.startswith(_CELL_SEPARATOR):
        stripped = stripped[1:]
    if stripped.endswith(_CELL_SEPARATOR):
        stripped = stripped[:-1]
    return tuple(cell.strip() for cell in stripped.split(_CELL_SEPARATOR))


def _strip_quotes(line: str) -> str:
    """Remove block-quote markers, which wrap prose without changing it."""
    result = line
    while True:
        stripped = result.lstrip(" ")
        if len(result) - len(stripped) > _INDENT_LIMIT or not stripped.startswith(_QUOTE_PREFIX):
            return result
        result = stripped[1:]
        if result.startswith(" "):
            result = result[1:]


def _run_length(text: str, index: int, *, character: str = "`") -> int:
    """Return how many consecutive ``character`` occur at ``index``."""
    length = 0
    while index + length < len(text) and text[index + length] == character:
        length += 1
    return length


def _find_run(line: str, start: int, length: int) -> int | None:
    """Return the index of the next backtick run of exactly ``length``."""
    index = start
    while index < len(line):
        if line[index] != "`":
            index += 1
            continue
        run = _run_length(line, index)
        if run == length:
            return index
        index += run
    return None


def _trim_span(content: str) -> str:
    """Apply CommonMark's one-space stripping rule to a span's content."""
    if len(content) > 1 and content.startswith(" ") and content.endswith(" ") and content.strip():
        return content[1:-1]
    return content
