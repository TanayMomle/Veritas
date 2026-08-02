"""Recognising an HTTP route in a decorator.

Routes are the part of an interface most likely to be documented and least
likely to be checked, which is why :class:`~veritas.core.models.SymbolKind` has
``ROUTE`` as a first-class kind rather than deriving it later.

Recognition is by decorator *shape*, not by framework: a call named after an
HTTP verb (or ``route``) whose first positional argument is a string literal
beginning with ``/``. That covers FastAPI, Flask, Starlette, Sanic, Quart and
anything that copies them, and it does not fire on ``@cache.get("key")``,
because that argument is not a path. Recognising by import instead would miss
the overwhelmingly common case where the application object is handed round the
project (``from .app import app``) rather than constructed in the module that
declares the route.

A route symbol carries its handler's signature, so a claim about a documented
query parameter has something to verify against, and no body hash, so it is
never mistaken for its own handler when renames are paired up.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Final

from veritas.adapters.parsing.nodes import (
    child_of_type,
    field_of,
    location_of,
    named_children,
    text_of,
)
from veritas.adapters.parsing.python.literals import STRING_NODES, string_value
from veritas.core.models.symbols import Symbol, SymbolKind

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from pathlib import PurePosixPath

    from tree_sitter import Node

__all__ = ["DEFAULT_ROUTE_METHOD", "HTTP_METHODS", "route_symbols"]

#: Decorator names that name their own HTTP method.
HTTP_METHODS: Final[frozenset[str]] = frozenset(
    {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
)

#: The framework-agnostic decorator, which declares its methods as an argument.
_GENERIC_DECORATOR: Final = "route"

#: What ``@app.route("/x")`` means when it names no methods. Flask's default,
#: and the one every framework that copied the spelling kept.
DEFAULT_ROUTE_METHOD: Final = "GET"

_METHODS_KEYWORD: Final = "methods"
_ROUTE_PATH_PREFIX: Final = "/"
_CALL: Final = "call"
_ATTRIBUTE: Final = "attribute"
_IDENTIFIER: Final = "identifier"
_KEYWORD_ARGUMENT: Final = "keyword_argument"
_LIST: Final = "list"


def route_symbols(
    handler: Symbol, decorators: Sequence[Node], data: bytes, path: PurePosixPath
) -> tuple[Symbol, ...]:
    """Return one symbol per route the decorators on ``handler`` declare.

    Two decorators, or one decorator naming two methods, produce two symbols:
    ``POST /v1/users`` and ``GET /v1/users`` are separately documentable facts.
    """
    symbols: list[Symbol] = []
    for decorator in decorators:
        symbols.extend(_symbols_for(handler, decorator, data, path))
    return tuple(symbols)


def _symbols_for(
    handler: Symbol, decorator: Node, data: bytes, path: PurePosixPath
) -> tuple[Symbol, ...]:
    """Return the routes declared by a single decorator node."""
    call = child_of_type(decorator, _CALL)
    if call is None:
        return ()
    name = _called_name(call, data)
    if name is None or name.lower() not in HTTP_METHODS | {_GENERIC_DECORATOR}:
        return ()

    arguments = field_of(call, "arguments")
    if arguments is None:
        return ()
    route_path = _first_string_argument(arguments, data)
    if route_path is None or not route_path.startswith(_ROUTE_PATH_PREFIX):
        return ()

    methods = (
        (name.upper(),) if name.lower() in HTTP_METHODS else _declared_methods(arguments, data)
    )
    return tuple(
        _route_symbol(handler, decorator, data, path, value=f"{method} {route_path}")
        for method in methods
    )


def _route_symbol(
    handler: Symbol, decorator: Node, data: bytes, path: PurePosixPath, *, value: str
) -> Symbol:
    """Return the symbol for one ``METHOD /path`` pair."""
    return Symbol(
        # The handler's name keeps routes unique across a repository, and the
        # bracketed suffix keeps two methods on one handler apart. It also
        # degrades usefully: a reference to the whole string normalises down to
        # the handler, because a documentation reference stops at the bracket.
        qualified_name=f"{handler.qualified_name}[{value}]",
        kind=SymbolKind.ROUTE,
        location=location_of(decorator, path),
        signature=handler.signature,
        value=value,
        docstring=handler.docstring,
        decorators=(text_of(decorator, data),),
        is_public=handler.is_public,
    )


def _called_name(call: Node, data: bytes) -> str | None:
    """Return the final name of a decorator call: ``app.get`` yields ``get``."""
    function = field_of(call, "function")
    if function is None:
        return None
    if function.type == _IDENTIFIER:
        return text_of(function, data)
    if function.type == _ATTRIBUTE:
        attribute = field_of(function, "attribute")
        return None if attribute is None else text_of(attribute, data)
    return None


def _first_string_argument(arguments: Node, data: bytes) -> str | None:
    """Return the first positional argument if it is a string literal."""
    first = next(iter(named_children(arguments)), None)
    if first is None or first.type not in STRING_NODES:
        return None
    return string_value(first, data)


def _declared_methods(arguments: Node, data: bytes) -> tuple[str, ...]:
    """Return the methods named by ``methods=[...]``, or the framework default."""
    for argument in named_children(arguments):
        if argument.type != _KEYWORD_ARGUMENT:
            continue
        name = field_of(argument, "name")
        value = field_of(argument, "value")
        if name is None or text_of(name, data) != _METHODS_KEYWORD:
            continue
        if value is None or value.type != _LIST:
            break
        methods = tuple(
            dict.fromkeys(
                literal.upper()
                for element in named_children(value)
                if (literal := string_value(element, data))
            )
        )
        if methods:
            return methods
        break
    return (DEFAULT_ROUTE_METHOD,)
