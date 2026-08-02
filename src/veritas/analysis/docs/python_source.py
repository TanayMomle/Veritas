"""The :mod:`ast` boundary: every parse of documented Python happens here.

Documentation snippets are parsed with the standard library rather than with
tree-sitter, which stays dedicated to repository source. The two jobs are not
the same job:

* A repository file must be read even though the analyser did not write it, so
  the parser has to be tolerant enough to reach the end of a file it dislikes -
  and Phase 1 then *rejects* anything with an error, because a salvaged symbol
  cannot be defended (``docs/adr/0004-conservative-symbol-extraction.md``).
* A documented snippet only earns a claim if it is valid Python. Strictness is
  the property wanted, and :func:`ast.parse` is strict by construction. A
  snippet it rejects becomes a diagnostic, never a guess.

:mod:`ast` parses; it never executes, imports or evaluates. The guards below
turn every way a hostile or merely broken document can fail the parser -
syntax, recursion depth, allocation, null bytes - into ``None``, so extraction
degrades one snippet at a time.

Warnings are suppressed deliberately. A snippet containing ``"\\d"`` raises a
``SyntaxWarning`` at parse time, and a project that turns warnings into errors
would otherwise abort an analysis over a regular expression in a README.
"""

from __future__ import annotations

import ast
import warnings
from typing import Final

__all__ = ["MAX_SNIPPET_CHARS", "dotted_name", "parse_expression", "parse_module", "segment"]

#: Snippets longer than this are not read. A documented example is short by
#: nature; anything larger is generated output or an embedded file, and parsing
#: it buys nothing but time.
MAX_SNIPPET_CHARS: Final = 20_000

_PARSE_FAILURES: Final[tuple[type[Exception], ...]] = (
    SyntaxError,
    ValueError,
    MemoryError,
    RecursionError,
)


def parse_module(source: str) -> ast.Module | None:
    """Return the module ``source`` spells, or ``None`` if it is not valid Python."""
    if len(source) > MAX_SNIPPET_CHARS:
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(source)
    except _PARSE_FAILURES:
        return None


def parse_expression(source: str) -> ast.expr | None:
    """Return the expression ``source`` spells, or ``None`` if it is not one."""
    if len(source) > MAX_SNIPPET_CHARS:
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(source, mode="eval").body
    except _PARSE_FAILURES:
        return None


def segment(source: str, node: ast.AST) -> str | None:
    """Return the source text ``node`` was parsed from.

    The text as written, never :func:`ast.unparse`. Unparsing normalises
    quoting and spacing, and Veritas compares what documentation *says* to what
    code *says* - a rewritten quote is a mismatch the author never wrote.
    """
    return ast.get_source_segment(source, node)


def dotted_name(node: ast.expr) -> str | None:
    """Return the dotted name ``node`` spells, or ``None``.

    ``client.fetch`` yields ``"client.fetch"``; a subscript or a call in the
    middle of the chain yields ``None``, because the reference documentation
    made cannot then be written as a symbol name.
    """
    parts: list[str] = []
    current = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if not isinstance(current, ast.Name):
        return None
    parts.append(current.id)
    return ".".join(reversed(parts))
