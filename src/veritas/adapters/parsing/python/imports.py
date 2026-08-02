"""What names a module borrowed, and where each came from.

An import table is how a later stage resolves a name a documented example uses
(``Client`` in a README snippet) back to the symbol it actually refers to
(``mypkg.client.Client``). It is collected here, with the rest of what one parse
of a file can observe, rather than re-parsing the file when that stage arrives.

Bindings are recorded first-wins, because the shape that produces duplicates is
a deliberate fallback::

    try:
        from ._speedups import encode      # the one that matters
    except ImportError:
        from ._pure import encode

``from x import *`` is not recorded: it binds names this module cannot know
without reading ``x``. ``from __future__ import ...`` is not recorded either -
it binds no name a document could refer to.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from veritas.adapters.parsing.nodes import field_of, text_of

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from tree_sitter import Node

__all__ = ["collect_imports"]

_IMPORT: Final = "import_statement"
_IMPORT_FROM: Final = "import_from_statement"
_ALIASED_IMPORT: Final = "aliased_import"
_DOTTED_NAME: Final = "dotted_name"
_IMPORT_STATEMENTS: Final[frozenset[str]] = frozenset({_IMPORT, _IMPORT_FROM})


def collect_imports(root: Node, data: bytes) -> Mapping[str, str]:
    """Return every name bound by an import, mapped to its dotted origin.

    ``import json as j`` yields ``{"j": "json"}`` and ``from a.b import c`` yields
    ``{"c": "a.b.c"}``. A plain ``import os.path`` maps to itself: the reference
    a document would write is already the full path.

    Imports anywhere in the file are collected, not only module-level ones -
    a conditional or function-local import binds a real name.
    """
    bindings: dict[str, str] = {}
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in _IMPORT_STATEMENTS:
            _record(node, data, bindings)
            continue
        stack.extend(reversed(node.children))
    return MappingProxyType(bindings)


def _record(statement: Node, data: bytes, bindings: dict[str, str]) -> None:
    """Add the bindings introduced by one import statement."""
    prefix = _module_prefix(statement, data)
    for name in statement.children_by_field_name("name"):
        binding = _binding(name, data, prefix=prefix)
        if binding is not None:
            bindings.setdefault(*binding)


def _module_prefix(statement: Node, data: bytes) -> str:
    """Return the module a ``from`` import draws on, or ``""`` for a plain import."""
    if statement.type != _IMPORT_FROM:
        return ""
    module = field_of(statement, "module_name")
    return "" if module is None else text_of(module, data)


def _binding(name: Node, data: bytes, *, prefix: str) -> tuple[str, str] | None:
    """Return the ``(local name, dotted origin)`` pair one clause introduces."""
    if name.type == _ALIASED_IMPORT:
        target = field_of(name, "name")
        alias = field_of(name, "alias")
        if target is None or alias is None:
            return None
        return (text_of(alias, data), _join(prefix, text_of(target, data)))
    if name.type == _DOTTED_NAME:
        imported = text_of(name, data)
        return (imported, _join(prefix, imported))
    return None


def _join(prefix: str, name: str) -> str:
    """Join a module prefix to an imported name, respecting relative imports."""
    if not prefix:
        return name
    # ``from . import x`` and ``from .pkg import x`` differ only in whether the
    # prefix already ends in the separator.
    separator = "" if prefix.endswith(".") else "."
    return f"{prefix}{separator}{name}"
