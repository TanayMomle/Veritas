"""Reading a string literal without evaluating it.

Docstrings, route paths and CLI flags are all string literals, and all three are
read the same way: take the grammar's content nodes and leave the quoting alone.
Nothing here calls :func:`ast.literal_eval` or anything like it - escape
sequences stay exactly as the author wrote them, which is what documentation is
compared against.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from veritas.adapters.parsing.nodes import child_of_type, named_children, text_of

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from tree_sitter import Node

__all__ = ["STRING_NODES", "string_prefix", "string_value"]

_STRING: Final = "string"
_CONCATENATED_STRING: Final = "concatenated_string"
_STRING_START: Final = "string_start"
_STRING_CONTENT: Final = "string_content"

#: Node types that hold a string literal, including implicit concatenation.
STRING_NODES: Final[frozenset[str]] = frozenset({_STRING, _CONCATENATED_STRING})


def string_value(node: Node, data: bytes) -> str | None:
    """Return the contents of a string literal node, or ``None`` for other nodes.

    An empty literal returns ``""``, which is deliberately distinct from
    ``None``: one is a string that says nothing, the other is not a string.
    """
    if node.type not in STRING_NODES:
        return None
    pieces: list[str] = []
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type == _STRING_CONTENT:
            pieces.append(text_of(current, data))
            continue
        stack.extend(reversed(current.children))
    return "".join(pieces)


def string_prefix(node: Node, data: bytes) -> frozenset[str]:
    """Return the lowercase prefix letters of a literal, such as ``{"r"}``.

    Reported across every part of an implicitly concatenated literal, because a
    single ``f`` anywhere in it changes what the expression is.
    """
    letters: set[str] = set()
    for candidate in (node, *named_children(node)):
        start = child_of_type(candidate, _STRING_START)
        if start is not None:
            letters.update(text_of(start, data).lower().rstrip("\"'"))
    return frozenset(letters)
