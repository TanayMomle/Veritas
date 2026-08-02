"""Reading a value out of documentation without evaluating it.

Documentation writes ``30``, ``"utf-8"``, ``None``, ``DEFAULT_TIMEOUT``. The
symbol table stores the same things as source text, never as objects, so the
comparison verification will make is text against text: ``timeout=30`` and
``timeout=DEFAULT_TIMEOUT`` are different claims even when they are the same
number.

Recognition is done by :mod:`ast`, not by a pattern. A regular expression that
accepts ``30`` also accepts ``30 seconds``, and the second is prose that happens
to start with a literal. Parsing the candidate and inspecting the node type is
the difference between "this is a value" and "this begins with digits".

Nothing here is evaluated, and nothing is re-rendered: the text is returned as
the author wrote it. Unparsing would silently rewrite ``'utf-8'`` to ``"utf-8"``
and produce a mismatch against a symbol table that recorded the original.
"""

from __future__ import annotations

import ast
from typing import Final

from veritas.analysis.docs.python_source import parse_expression

__all__ = ["MAX_VALUE_LENGTH", "normalize_value", "parse_type_expression"]

#: Values longer than this are not documentation of a value; they are prose that
#: happens to parse.
MAX_VALUE_LENGTH: Final = 200

# Underscore is deliberately absent: ``_DEFAULT`` and ``__all__`` are names, and
# stripping it would rewrite them into different ones. This matches the rule
# ``veritas.shared.text.normalize_symbol_reference`` applies to references.
_MARKUP: Final = "`* \t"
_TRAILING: Final = ".,;:"

#: Expression shapes a documented *value* may take.
_VALUE_NODES: Final[tuple[type[ast.expr], ...]] = (
    ast.Constant,
    ast.Name,
    ast.Attribute,
    ast.Tuple,
    ast.List,
    ast.Dict,
    ast.Set,
)

#: Expression shapes a documented *type* may take. ``int | None`` is a BinOp,
#: ``list[str]`` a Subscript, and ``None`` a Constant.
_TYPE_NODES: Final[tuple[type[ast.expr], ...]] = (
    ast.Constant,
    ast.Name,
    ast.Attribute,
    ast.Subscript,
    ast.BinOp,
    ast.Tuple,
)


def normalize_value(text: str) -> str | None:
    """Return ``text`` as a documented value, or ``None`` if it is not one.

    Strips the markup documentation wraps values in and the punctuation a
    sentence ends with, then requires what remains to parse as a literal, a
    dotted name, or a container of those. ``"`30`."`` yields ``"30"``;
    ``"30 seconds"`` yields ``None``.
    """
    candidate = _strip_markup(text)
    if not candidate or len(candidate) > MAX_VALUE_LENGTH:
        return None
    parsed = parse_expression(candidate)
    if parsed is None:
        return None
    if isinstance(parsed, ast.UnaryOp) and isinstance(parsed.operand, ast.Constant):
        return candidate  # a negative number is spelled as an operator
    if isinstance(parsed, ast.Name) and not candidate.isupper():
        # "Defaults to none." parses as a name and reads as a value; it is a
        # sentence. A bare lower-case word is prose, and claiming it would put
        # `none` up against a real default of `None` and call that a break.
        # `None`, `True` and `False` are constants, not names, so they survive.
        return None
    return candidate if isinstance(parsed, _VALUE_NODES) else None


def parse_type_expression(text: str) -> str | None:
    """Return ``text`` as a documented type, or ``None`` if it is not one.

    Accepts what an annotation may be written as - ``int``, ``list[str]``,
    ``int | None``, ``mypkg.Client`` - and rejects a description that merely
    begins with a word.
    """
    candidate = _strip_markup(text)
    if not candidate or len(candidate) > MAX_VALUE_LENGTH:
        return None
    parsed = parse_expression(candidate)
    if parsed is None or not isinstance(parsed, _TYPE_NODES):
        return None
    if isinstance(parsed, ast.BinOp) and not isinstance(parsed.op, ast.BitOr):
        return None
    return candidate


def _strip_markup(text: str) -> str:
    """Remove the emphasis, quoting and sentence punctuation around a value."""
    candidate = " ".join(text.split()).strip(_MARKUP)
    return candidate.rstrip(_TRAILING).strip(_MARKUP)
