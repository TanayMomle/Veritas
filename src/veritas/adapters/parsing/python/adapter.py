"""The Python :class:`~veritas.core.ports.LanguageAdapter`.

The traversal lives here and the extraction lives in its neighbours, which is
what keeps both testable: a builder is checked against one declaration, and the
walk is checked on which declarations it reaches.

Two scoping rules are deliberate and both are limits worth stating plainly:

* **Function bodies are not indexed.** What a function does internally is not
  interface, documentation does not refer to it, and the body hash already
  records that it changed. A nested ``def`` or ``class`` therefore yields no
  symbol.
* **Conditional blocks are.** ``if``, ``try`` and ``with`` at module or class
  level do not open a scope in Python, and the fallback definition inside an
  ``except ImportError`` is a real part of the module's surface. Skipping them
  would mean reporting a documented symbol as missing when it is merely
  conditional - a false positive, which is the expensive kind of mistake.

The walk is an explicit stack rather than recursion: input is untrusted, and a
deeply nested file must fail as a parse error rather than as a
``RecursionError`` escaping the engine.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Final

from veritas.adapters.parsing.nodes import child_of_type, field_of, named_children, text_of
from veritas.adapters.parsing.python.declarations import (
    Scope,
    class_symbol,
    constant_symbols,
    function_symbol,
    module_symbol,
)
from veritas.adapters.parsing.python.modules import DEFAULT_SOURCE_ROOTS, module_name
from veritas.adapters.parsing.python.routes import route_symbols
from veritas.adapters.parsing.treesitter import ParsedSource, parse_source, python_parser
from veritas.core.models.symbols import Symbol
from veritas.core.ports.language import LanguageAdapter
from veritas.shared.errors import DomainValidationError, ParseError

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from tree_sitter import Node, Parser

__all__ = ["PythonAdapter"]

_CLASS_DEFINITION: Final = "class_definition"
_FUNCTION_DEFINITION: Final = "function_definition"
_DECORATED_DEFINITION: Final = "decorated_definition"
_DECORATOR: Final = "decorator"
_EXPRESSION_STATEMENT: Final = "expression_statement"
_ASSIGNMENT: Final = "assignment"

#: Node types that group statements without introducing a scope. Their children
#: are read as though written where the block itself is.
_TRANSPARENT_BLOCKS: Final[frozenset[str]] = frozenset(
    {
        "block",
        "if_statement",
        "elif_clause",
        "else_clause",
        "try_statement",
        "except_clause",
        "except_group_clause",
        "finally_clause",
        "with_statement",
        "for_statement",
        "while_statement",
        "match_statement",
        "case_clause",
    }
)


class PythonAdapter(LanguageAdapter):
    """Extracts symbols from Python source using tree-sitter.

    The parser is built during construction, so a missing ``parsing`` extra is
    reported by the composition root that assembled the run rather than by the
    twentieth file of an analysis.
    """

    def __init__(self, *, source_roots: frozenset[str] = DEFAULT_SOURCE_ROOTS) -> None:
        """Build the adapter.

        Args:
            source_roots: Leading directory names that hold code without being
                part of its import path. ``src`` by default.

        Raises:
            ConfigurationError: If the ``parsing`` extra is not installed.
        """
        self._source_roots = source_roots
        self._parser: Parser = python_parser()

    @property
    def language(self) -> str:
        return "python"

    @property
    def file_extensions(self) -> frozenset[str]:
        # Stub files are deliberately absent: `client.pyi` and `client.py`
        # describe one module, and indexing both would put two declarations of
        # every symbol into a table that must have one.
        return frozenset({".py"})

    def parse(self, path: PurePosixPath, source: str) -> tuple[Symbol, ...]:
        """Return every symbol declared in ``source``, in declaration order.

        Raises:
            ParseError: If the file has a syntax error, or declares something
                Python itself would reject - a duplicate parameter name, say.
                Either way the file is not indexed and the run continues.
        """
        parsed = parse_source(self._parser, source, path=path)
        try:
            return self._symbols(parsed, path)
        except DomainValidationError as error:
            raise ParseError(
                "File declares something Python would reject",
                path=str(path),
                reason=error.message,
            ) from error

    def _symbols(self, parsed: ParsedSource, path: PurePosixPath) -> tuple[Symbol, ...]:
        """Return the module symbol followed by everything declared inside it."""
        qualified_name = module_name(path, source_roots=self._source_roots)
        module = module_symbol(parsed, path, qualified_name)
        scope = Scope(qualified_name=qualified_name, is_public=module.is_public)
        return (module, *self._walk(parsed, path, scope))

    def _walk(self, parsed: ParsedSource, path: PurePosixPath, scope: Scope) -> Iterator[Symbol]:
        """Yield declarations in source order, descending scope by scope."""
        data = parsed.data
        pending = _queue(named_children(parsed.root), scope)
        while pending:
            node, current = pending.pop()

            if node.type in _TRANSPARENT_BLOCKS:
                pending.extend(_queue(named_children(node), current))
                continue

            definition, decorator_nodes = _undecorate(node)
            if definition is None:
                continue
            decorators = tuple(text_of(each, data) for each in decorator_nodes)

            if definition.type == _CLASS_DEFINITION:
                declared = class_symbol(definition, data, path, current, decorators)
                if declared is None:
                    continue
                yield declared
                body = field_of(definition, "body")
                if body is not None:
                    inner = Scope.inside(declared, is_class=True)
                    pending.extend(_queue(named_children(body), inner))

            elif definition.type == _FUNCTION_DEFINITION:
                declared = function_symbol(definition, data, path, current, decorators)
                if declared is None:
                    continue
                yield declared
                yield from route_symbols(declared, decorator_nodes, data, path)

            elif definition.type == _EXPRESSION_STATEMENT:
                assignment = child_of_type(definition, _ASSIGNMENT)
                if assignment is not None:
                    yield from constant_symbols(assignment, data, path, current)


def _queue(nodes: tuple[Node, ...], scope: Scope) -> list[tuple[Node, Scope]]:
    """Return stack entries that pop in source order."""
    return [(node, scope) for node in reversed(nodes)]


def _undecorate(node: Node) -> tuple[Node | None, tuple[Node, ...]]:
    """Split a possibly decorated declaration into its definition and decorators."""
    if node.type != _DECORATED_DEFINITION:
        return (node, ())
    decorators = tuple(child for child in node.children if child.type == _DECORATOR)
    return (field_of(node, "definition"), decorators)
