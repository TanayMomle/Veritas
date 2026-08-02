"""Typed helpers over a tree-sitter node, shared by every language package.

Two rules are enforced here rather than repeated in each extractor:

* **Text comes from the parsed byte buffer.** Node offsets are byte offsets into
  UTF-8, so slicing anything else is a correctness bug that only appears on
  files containing non-ASCII characters.
* **Locations carry lines, never columns.** Tree-sitter reports a column as a
  byte offset within the line, which is not the character offset a reader or an
  editor means. A wrong column in a citation is worse than an absent one, and
  :class:`~veritas.core.models.SourceLocation` makes columns optional precisely
  so a parser that cannot supply them honestly may decline.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from veritas.core.models.location import SourceLocation

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from collections.abc import Collection, Iterator
    from pathlib import PurePosixPath

    from tree_sitter import Node

__all__ = [
    "child_of_type",
    "field_of",
    "iter_tokens",
    "location_of",
    "named_children",
    "text_of",
]

#: Node types that carry no meaning for a body comparison. Reformatting a file
#: or rewriting its comments must not read as a behaviour change.
_IGNORED_TOKENS: Final[frozenset[str]] = frozenset({"comment"})


def text_of(node: Node, data: bytes) -> str:
    """Return the source text ``node`` spans."""
    return data[node.start_byte : node.end_byte].decode("utf-8")


def named_children(node: Node) -> tuple[Node, ...]:
    """Return the node's named children, skipping punctuation and keywords."""
    return tuple(child for child in node.children if child.is_named)


def child_of_type(node: Node, type_name: str) -> Node | None:
    """Return the first direct child of ``type_name``, or ``None``."""
    for child in node.children:
        if child.type == type_name:
            return child
    return None


def field_of(node: Node, field_name: str) -> Node | None:
    """Return the child bound to ``field_name``, or ``None``."""
    return node.child_by_field_name(field_name)


def location_of(node: Node, path: PurePosixPath) -> SourceLocation:
    """Return the 1-indexed inclusive line span ``node`` occupies in ``path``.

    Tree-sitter points at the end of the last token a declaration contains, not
    at the blank lines after it, so the span is used as reported.
    """
    return SourceLocation(
        path=path, start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1
    )


def iter_tokens(node: Node, data: bytes, *, skip: Collection[Node] = ()) -> Iterator[str]:
    """Yield the text of every leaf under ``node``, in source order.

    Comments are omitted and whitespace never appears, so the result depends on
    what the code *says* rather than on how it is laid out. ``skip`` excludes
    whole subtrees, which is how a docstring is kept out of a body hash.
    """
    skipped = {id(node) for node in skip}
    stack = [node]
    while stack:
        current = stack.pop()
        if id(current) in skipped or current.type in _IGNORED_TOKENS:
            continue
        if not current.children:
            yield text_of(current, data)
            continue
        stack.extend(reversed(current.children))
