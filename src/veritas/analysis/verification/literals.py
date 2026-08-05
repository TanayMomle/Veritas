"""Comparing a documented value with the source text the declaration carries.

Both sides of every comparison are text: ``Claim.asserted_value`` is what the
documentation wrote, ``Parameter.default`` and ``Symbol.value`` are what the code
wrote. Comparing them as strings is wrong in both directions - ``'utf-8'`` and
``"utf-8"`` are the same value spelled differently, and ``30`` and
``DEFAULT_TIMEOUT`` are different spellings that may be the same value.

The rule that resolves both, and the reason this module exists at all:

**Two values are compared only when both are literals.** A literal is evaluated
with :func:`ast.literal_eval` - which parses and never executes - and the two are
compared by :func:`repr`, so quoting and integer base normalise away while type
and magnitude do not. When either side names something instead of stating it, the
answer is :data:`None`: not equal, not unequal, *not comparable*, which a rule
must turn into an abstention rather than a verdict.

Sets are refused. Their :func:`repr` depends on hash ordering, which is not
stable across processes, and a verdict that changes with ``PYTHONHASHSEED`` is
not a verdict.

Types are compared the same way and with the same caution. ``int`` against
``str`` is a contradiction; ``Client`` against ``mypkg.Client`` is one name
written at two levels of qualification, and saying which the author meant would
be a guess.
"""

from __future__ import annotations

import ast
import warnings
from typing import Final

from veritas.analysis.docs.python_source import parse_expression

__all__ = [
    "MAX_COMPARABLE_CHARS",
    "literal_repr",
    "simple_type",
    "types_agree",
    "values_agree",
]

#: Text longer than this is not a documented value; it is prose, a generated
#: blob, or a data table that happens to parse. Comparing it buys nothing.
MAX_COMPARABLE_CHARS: Final = 200

_LITERAL_FAILURES: Final[tuple[type[Exception], ...]] = (
    SyntaxError,
    ValueError,
    TypeError,
    MemoryError,
    RecursionError,
)

#: Values whose :func:`repr` is stable across processes and implementations.
_STABLE_SCALARS: Final[tuple[type, ...]] = (str, bytes, int, float, complex, bool, type(None))

#: Expression shapes a *simple* type may take. Deliberately excludes
#: ``Subscript`` and ``BinOp``: ``list[str]`` against ``Sequence[str]`` is a
#: modelling choice rather than a contradiction, and Veritas does not arbitrate
#: modelling choices.
_SIMPLE_TYPE_NODES: Final[tuple[type[ast.expr], ...]] = (ast.Name, ast.Attribute, ast.Constant)


def literal_repr(text: str) -> str | None:
    """Return a canonical rendering of the literal ``text`` spells, or ``None``.

    ``"30"`` and ``"0x1E"`` both yield ``"30"``; ``"'utf-8'"`` and ``'"utf-8"'``
    both yield ``"'utf-8'"``; ``"DEFAULT_TIMEOUT"`` yields ``None`` because it
    names a value rather than stating one.
    """
    evaluated = _evaluate(text)
    return None if evaluated is None else repr(evaluated[0])


def values_agree(documented: str, declared: str) -> bool | None:
    """Return whether two values match, or ``None`` if they cannot be compared.

    ``None`` is the important answer. It means a rule has no basis for a verdict
    and must abstain - never that the values differ.
    """
    left = _evaluate(documented)
    right = _evaluate(declared)
    if left is None or right is None:
        return None
    return _same(left[0], right[0])


def _same(left: object, right: object) -> bool:
    """Whether two evaluated literals state the same value.

    Canonical rendering decides it, with one exception: a documented ``30``
    against a declared ``30.0`` is the same default, and a reader copying either
    is right. ``bool`` is excluded from that numeric equality deliberately -
    ``True`` and ``1`` are the same number and are not the same documentation.
    """
    if repr(left) == repr(right):
        return True
    return _is_number(left) and _is_number(right) and left == right


def _is_number(value: object) -> bool:
    """Whether ``value`` is a number whose width is not part of the claim."""
    return isinstance(value, int | float) and not isinstance(value, bool)


def _evaluate(text: str) -> tuple[object] | None:
    """Return the literal ``text`` spells, wrapped, or ``None`` if it is not one.

    Wrapped so that a literal ``None`` - a perfectly ordinary documented default
    - is distinguishable from text that is not a literal at all.
    """
    candidate = text.strip()
    if not candidate or len(candidate) > MAX_COMPARABLE_CHARS:
        return None
    try:
        with warnings.catch_warnings():
            # A documented value may contain an invalid escape sequence. A
            # project that turns warnings into errors must not fail an analysis
            # over one.
            warnings.simplefilter("ignore")
            value = ast.literal_eval(candidate)
    except _LITERAL_FAILURES:
        return None
    return (value,) if _is_stable(value) else None


def simple_type(text: str) -> str | None:
    """Return ``text`` as a simple type expression, or ``None`` if it is not one.

    Accepts a bare name, a dotted name and the constant ``None``. A subscript, a
    union and anything that is prose yield ``None``.
    """
    candidate = " ".join(text.split())
    if not candidate or len(candidate) > MAX_COMPARABLE_CHARS:
        return None
    parsed = parse_expression(candidate)
    if parsed is None or not isinstance(parsed, _SIMPLE_TYPE_NODES):
        return None
    if isinstance(parsed, ast.Constant) and parsed.value is not None:
        # ``None`` is a type; ``30`` and ``"bytes"`` are values that parsed.
        return None
    return candidate


def types_agree(documented: str, declared: str) -> bool | None:
    """Return whether two type expressions match, or ``None`` if not comparable.

    Differing qualification is not a contradiction: a docstring writing
    ``Client`` for an annotation reading ``mypkg.Client`` is the overwhelmingly
    common case, and deciding it were a different type would be a guess.
    """
    left = simple_type(documented)
    right = simple_type(declared)
    if left is None or right is None:
        return None
    if left == right:
        return True
    if left.rpartition(".")[2] == right.rpartition(".")[2]:
        return None
    return False


def _is_stable(value: object) -> bool:
    """Whether ``value`` renders identically in every process."""
    if isinstance(value, set | frozenset):
        return False
    if isinstance(value, tuple | list):
        return all(_is_stable(item) for item in value)
    if isinstance(value, dict):
        return all(_is_stable(key) and _is_stable(item) for key, item in value.items())
    return value is Ellipsis or isinstance(value, _STABLE_SCALARS)
