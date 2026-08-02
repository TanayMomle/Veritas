"""Turning one declaration node into one :class:`~veritas.core.models.Symbol`.

Each builder is a pure function of a node and the scope it was read in. Nothing
here walks the tree - that is the adapter's job - so a builder can be tested
against a single declaration, and the traversal can be tested without caring
what a class declaration looks like.

Publicity is decided by Python's own convention and inherited down the scope
chain: a method of a private class is private, because documentation is not
expected to describe it. Dunders are public - ``Client.__init__`` is documented
constantly - while a single leading underscore, or a mangled ``__name``, is not.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from veritas.adapters.parsing.nodes import field_of, location_of, text_of
from veritas.adapters.parsing.python.bodies import read_body
from veritas.adapters.parsing.python.signatures import build_signature
from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import Symbol, SymbolKind

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from pathlib import PurePosixPath

    from tree_sitter import Node

    from veritas.adapters.parsing.treesitter import ParsedSource

__all__ = [
    "Scope",
    "class_symbol",
    "constant_symbols",
    "function_symbol",
    "is_public_name",
    "module_symbol",
]

_IDENTIFIER: Final = "identifier"


def is_public_name(name: str) -> bool:
    """Return whether ``name`` is part of the surface documentation describes."""
    if name.startswith("__") and name.endswith("__"):
        return True
    return not name.startswith("_")


@dataclass(frozen=True, slots=True)
class Scope:
    """The namespace a declaration is read in.

    Attributes:
        qualified_name: Dotted name of the enclosing module or class.
        is_class: Whether the enclosing scope is a class, which is the only
            thing that distinguishes a method from a function.
        is_public: Whether the enclosing scope is itself public.
    """

    qualified_name: str
    is_class: bool = False
    is_public: bool = True

    def child(self, name: str) -> str:
        """Return the qualified name of ``name`` declared in this scope."""
        return f"{self.qualified_name}.{name}"

    @classmethod
    def inside(cls, declaration: Symbol, *, is_class: bool) -> Scope:
        """Return the scope a declaration opens.

        Takes the symbol rather than its name so publicity is decided once, at
        the declaration, instead of being recomputed by everything that
        descends into it.
        """
        return cls(
            qualified_name=declaration.qualified_name,
            is_class=is_class,
            is_public=declaration.is_public,
        )


def module_symbol(parsed: ParsedSource, path: PurePosixPath, qualified_name: str) -> Symbol:
    """Return the symbol representing the file itself."""
    return Symbol(
        qualified_name=qualified_name,
        kind=SymbolKind.MODULE,
        location=SourceLocation(path=path, start_line=1, end_line=parsed.line_count),
        docstring=read_body(parsed.root, parsed.data, fingerprint=False).docstring,
        is_public=all(is_public_name(segment) for segment in qualified_name.split(".")),
    )


def class_symbol(
    node: Node, data: bytes, path: PurePosixPath, scope: Scope, decorators: tuple[str, ...]
) -> Symbol | None:
    """Return the symbol for a ``class_definition``, or ``None`` if it is unnamed."""
    name = _declared_name(node, data)
    if name is None:
        return None
    return Symbol(
        qualified_name=scope.child(name),
        kind=SymbolKind.CLASS,
        location=location_of(node, path),
        docstring=read_body(field_of(node, "body"), data, fingerprint=False).docstring,
        decorators=decorators,
        is_public=scope.is_public and is_public_name(name),
    )


def function_symbol(
    node: Node, data: bytes, path: PurePosixPath, scope: Scope, decorators: tuple[str, ...]
) -> Symbol | None:
    """Return the symbol for a ``function_definition``, or ``None`` if unnamed."""
    name = _declared_name(node, data)
    if name is None:
        return None
    body = read_body(field_of(node, "body"), data, fingerprint=True)
    return Symbol(
        qualified_name=scope.child(name),
        kind=SymbolKind.METHOD if scope.is_class else SymbolKind.FUNCTION,
        location=location_of(node, path),
        signature=build_signature(node, data),
        docstring=body.docstring,
        body_hash=body.fingerprint,
        decorators=decorators,
        is_public=scope.is_public and is_public_name(name),
    )


def constant_symbols(
    node: Node, data: bytes, path: PurePosixPath, scope: Scope
) -> tuple[Symbol, ...]:
    """Return the symbols bound by an ``assignment`` node.

    Only a plain ``NAME = value`` or ``NAME: T = value`` binding is indexed.
    Tuple unpacking and attribute targets are skipped: neither gives
    documentation a name it could refer to, and inferring one would mean
    guessing. A bare ``NAME: T`` annotation is indexed with no value, because
    the name exists even though nothing was bound to it.

    Values are stored as raw source text. Normalising the whitespace would
    corrupt the contents of a string literal, and evaluating it would mean
    running the repository under analysis.
    """
    target = field_of(node, "left")
    if target is None or target.type != _IDENTIFIER:
        return ()
    name = text_of(target, data)
    value = field_of(node, "right")
    return (
        Symbol(
            qualified_name=scope.child(name),
            kind=SymbolKind.CONSTANT,
            location=location_of(node, path),
            value=text_of(value, data) if value is not None else None,
            is_public=scope.is_public and is_public_name(name),
        ),
    )


def _declared_name(node: Node, data: bytes) -> str | None:
    """Return the identifier a definition binds, or ``None``."""
    name = field_of(node, "name")
    if name is None or name.type != _IDENTIFIER:
        return None
    return text_of(name, data)
