"""Serialising symbols and changes for the golden snapshots.

The snapshots are the determinism net: they fail when extraction or comparison
changes at all, which is what makes an accidental change impossible to merge
without noticing. Serialisation lives in the test suite rather than in
``veritas`` because nothing in the product needs it yet - inventing a wire
format before there is a consumer would be guessing at one.

Regenerating a snapshot is deliberately a two-step manual act, so the diff is
read before it is committed::

    .venv/Scripts/python -m tests.regenerate_golden
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from veritas.core.models import ChangeSet, SemanticChange, Signature, Symbol

GOLDEN_ROOT = Path(__file__).resolve().parent / "fixtures" / "symbols"


def symbol_json(symbol: Symbol) -> dict[str, Any]:
    """Return a symbol as plain JSON data."""
    return {
        "qualified_name": symbol.qualified_name,
        "kind": symbol.kind.value,
        "location": str(symbol.location),
        "signature": _signature_json(symbol.signature),
        "value": symbol.value,
        "docstring": symbol.docstring,
        "body_hash": symbol.body_hash,
        "decorators": list(symbol.decorators),
        "is_public": symbol.is_public,
    }


def change_json(change: SemanticChange) -> dict[str, Any]:
    """Return a semantic change as plain JSON data."""
    return {
        "kind": change.kind.value,
        "qualified_name": change.qualified_name,
        "target": change.target,
        "before": change.before,
        "after": change.after,
        "previous_qualified_name": change.previous_qualified_name,
        "location": None if change.location is None else str(change.location),
        "is_breaking": change.is_breaking,
    }


def symbols_json(symbols: Iterable[Symbol]) -> list[dict[str, Any]]:
    """Return every symbol as plain JSON data."""
    return [symbol_json(symbol) for symbol in symbols]


def changes_json(changes: ChangeSet) -> list[dict[str, Any]]:
    """Return every change as plain JSON data."""
    return [change_json(change) for change in changes]


def read_golden(name: str) -> Sequence[dict[str, Any]]:
    """Return the recorded snapshot called ``name``."""
    loaded: Sequence[dict[str, Any]] = json.loads((GOLDEN_ROOT / name).read_text(encoding="utf-8"))
    return loaded


def write_golden(name: str, payload: Sequence[dict[str, Any]]) -> None:
    """Overwrite the snapshot called ``name``. Used only by the regenerator.

    Newlines are written literally: development happens on Windows and CI runs
    on Linux, and a snapshot that changes line endings depending on who
    regenerated it is a diff nobody can read.
    """
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    (GOLDEN_ROOT / name).write_text(f"{text}\n", encoding="utf-8", newline="\n")


def _signature_json(signature: Signature | None) -> dict[str, Any] | None:
    """Return a signature as plain JSON data, parameter kinds included.

    Rendering it as a string would hide exactly what the adapter is hardest to
    get right: whether a parameter is positional-only, keyword-only or variadic.
    """
    if signature is None:
        return None
    return {
        "parameters": [
            {
                "name": parameter.name,
                "kind": parameter.kind.value,
                "position": parameter.position,
                "annotation": parameter.annotation,
                "default": parameter.default,
            }
            for parameter in signature.parameters
        ],
        "return_annotation": signature.return_annotation,
        "is_async": signature.is_async,
    }
