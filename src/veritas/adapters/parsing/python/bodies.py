"""Docstrings and body hashes: the two facts read from a block rather than a name.

They answer different questions and are deliberately kept apart:

* the **docstring** is documentation attached to the symbol, so a change to it
  is evidence that the author already addressed the code change;
* the **body hash** is a digest of what the implementation does, so a change to
  it is the trigger for re-examining prose that describes behaviour.

The hash is taken over the block's leaf tokens with comments and the docstring
removed, which makes it insensitive to reformatting: reflowing a function or
rewrapping its comments is not a behaviour change, and reporting it as one is
how a tool teaches reviewers to ignore it.
"""

from __future__ import annotations

from dataclasses import dataclass
from inspect import cleandoc
from typing import TYPE_CHECKING, Final

from veritas.adapters.parsing.nodes import iter_tokens, named_children
from veritas.adapters.parsing.python.literals import STRING_NODES, string_prefix, string_value
from veritas.shared.text import stable_fingerprint

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from tree_sitter import Node

__all__ = ["BodyFacts", "docstring_nodes", "read_body"]

_EXPRESSION_STATEMENT: Final = "expression_statement"

#: String prefixes that disqualify a leading literal from being a docstring.
#: Python only treats a plain (or ``r``/``u``-prefixed) literal as one; an
#: f-string or bytes literal in that position is an ordinary expression.
_NON_DOCSTRING_PREFIXES: Final[frozenset[str]] = frozenset({"f", "b"})


@dataclass(frozen=True, slots=True)
class BodyFacts:
    """What a block says about itself.

    Attributes:
        docstring: The leading string literal, dedented, or ``None``.
        fingerprint: Digest of the implementation, or ``None`` when the caller
            did not ask for one.
    """

    docstring: str | None = None
    fingerprint: str | None = None


def read_body(body: Node | None, data: bytes, *, fingerprint: bool) -> BodyFacts:
    """Return the docstring and, optionally, the body hash of ``body``.

    ``fingerprint`` is requested only for callables. Hashing a class body would
    make every method edit register as a change to the class as well, which
    duplicates a signal the method already carries.
    """
    if body is None:
        return BodyFacts()

    statement, literal = docstring_nodes(body, data)
    digest = (
        stable_fingerprint(iter_tokens(body, data, skip=(statement,) if statement else ()))
        if fingerprint
        else None
    )
    return BodyFacts(
        docstring=None if literal is None else cleandoc(string_value(literal, data) or ""),
        fingerprint=digest,
    )


def docstring_nodes(body: Node, data: bytes) -> tuple[Node | None, Node | None]:
    """Return the docstring's statement and literal nodes, or ``(None, None)``.

    Both are needed: the literal supplies the text, and the statement is the
    subtree the body hash has to exclude. Public because the docstring
    *document* source must recognise a docstring exactly as the indexer does -
    two answers to "is this leading literal documentation?" would mean a
    document extracted from text no symbol claims to carry.
    """
    statement = next(iter(named_children(body)), None)
    if statement is None or statement.type != _EXPRESSION_STATEMENT:
        return (None, None)
    literal = next(iter(named_children(statement)), None)
    if literal is None or literal.type not in STRING_NODES:
        return (None, None)
    if _NON_DOCSTRING_PREFIXES & string_prefix(literal, data):
        return (None, None)
    return (statement, literal)
