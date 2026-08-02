"""The tree-sitter boundary: grammar loading and one safe parse call.

Every import of ``tree_sitter`` in Veritas happens here. Two consequences are
deliberate:

* A grammar-API change - and the Python bindings have had several - is a change
  to this file, not to nine extractors.
* The import is lazy and its failure is translated. Per
  ``docs/adr/0003-optional-embeddings.md`` a missing extra must be reported at
  construction time, naming the extra, rather than as an ``ImportError`` raised
  midway through analysing a repository.

A file whose tree contains a syntax error is rejected outright rather than
partially recovered. Tree-sitter will happily hand back a tree for input Python
itself would refuse to compile; the symbols salvaged from it are exactly the
ones nobody can defend, and a wrong symbol table produces a confident wrong
finding. A rejected file is counted in
:attr:`~veritas.core.models.AnalysisStats.parse_failures`, so the gap stays
visible.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING, Final

from veritas.shared.errors import ConfigurationError, ParseError

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from pathlib import PurePosixPath

    from tree_sitter import Language, Node, Parser

__all__ = ["PARSING_EXTRA", "ParsedSource", "parse_source", "python_parser"]

#: Shown verbatim in the error raised when the extra is missing.
PARSING_EXTRA: Final = 'pip install "veritas[parsing]"'


@dataclass(frozen=True, slots=True)
class ParsedSource:
    """A parsed file, together with the buffer its offsets refer to.

    Tree-sitter reports positions as byte offsets into the UTF-8 encoding of the
    source, not as indices into a :class:`str`. Carrying the exact buffer that
    was parsed alongside the tree is what keeps node text correct for any file
    containing a character outside ASCII - slicing the decoded string with those
    offsets silently corrupts it.
    """

    root: Node
    data: bytes
    line_count: int


@cache
def _python_language() -> Language:
    """Return the Python grammar, loaded once per process."""
    try:
        import tree_sitter  # noqa: PLC0415 - lazy by design; see the module docstring
        import tree_sitter_python  # noqa: PLC0415
    except ImportError as error:
        raise ConfigurationError(
            "Python parsing requires the 'parsing' extra",
            install=PARSING_EXTRA,
            missing=error.name,
        ) from error
    return tree_sitter.Language(tree_sitter_python.language())


def python_parser() -> Parser:
    """Return a new parser for the Python grammar.

    A parser holds mutable state, so callers get their own rather than sharing
    one. The grammar behind it is cached and shared, which is the expensive part.

    Raises:
        ConfigurationError: If the ``parsing`` extra is not installed.
    """
    try:
        import tree_sitter  # noqa: PLC0415 - lazy by design; see the module docstring
    except ImportError as error:  # pragma: no cover - _python_language raises first
        raise ConfigurationError(
            "Python parsing requires the 'parsing' extra",
            install=PARSING_EXTRA,
            missing=error.name,
        ) from error
    return tree_sitter.Parser(_python_language())


def parse_source(parser: Parser, source: str, *, path: PurePosixPath) -> ParsedSource:
    """Parse ``source`` and reject anything containing a syntax error.

    Args:
        parser: A parser from :func:`python_parser`.
        source: File contents.
        path: Repository-relative path, used only to describe failures.

    Raises:
        ParseError: If the source cannot be parsed cleanly. Callers must treat
            this as a per-file degradation and continue.
    """
    data = source.encode("utf-8")
    tree = parser.parse(data)
    root = tree.root_node
    if root.has_error:
        raise ParseError(
            "File contains a syntax error and was not indexed",
            path=str(path),
            line=_first_error_line(root),
        )
    return ParsedSource(root=root, data=data, line_count=max(len(source.splitlines()), 1))


def _first_error_line(root: Node) -> int:
    """Return the 1-indexed line of the first error node, or the file's first line."""
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "ERROR" or node.is_missing:
            return node.start_point[0] + 1
        stack.extend(reversed(node.children))
    return 1
