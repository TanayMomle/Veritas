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

from veritas.analysis.docs.provenance import ExtractionResult
from veritas.analysis.verification import VerificationResult
from veritas.core.models import ChangeSet, Claim, Finding, SemanticChange, Signature, Symbol

GOLDEN_ROOT = Path(__file__).resolve().parent / "fixtures" / "symbols"
DOCS_GOLDEN_ROOT = Path(__file__).resolve().parent / "fixtures" / "docs"
VERIFICATION_GOLDEN_ROOT = Path(__file__).resolve().parent / "fixtures" / "verification"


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


def claim_json(claim: Claim, result: ExtractionResult) -> dict[str, Any]:
    """Return a claim, with the evidence behind it, as plain JSON data.

    Provenance is snapshotted beside the claim rather than separately. The
    snapshot's job is to fail when extraction changes at all, and "the same
    claim, now for a different reason" is exactly such a change.
    """
    provenance = result.explain(claim)
    return {
        "kind": claim.kind.value,
        "subject": claim.subject,
        "location": str(claim.location),
        "raw_text": claim.raw_text,
        "asserted_value": claim.asserted_value,
        "asserted_signature": _signature_json(claim.asserted_signature),
        "target": claim.target,
        "confidence": claim.confidence,
        "rule": None if provenance is None else provenance.rule,
        "evidence": None if provenance is None else list(provenance.evidence),
    }


def claims_json(result: ExtractionResult) -> list[dict[str, Any]]:
    """Return every extracted claim as plain JSON data."""
    return [claim_json(claim, result) for claim in result.claims]


def diagnostics_json(result: ExtractionResult) -> list[dict[str, Any]]:
    """Return every extraction diagnostic as plain JSON data."""
    return [
        {
            "code": diagnostic.code.value,
            "location": None if diagnostic.location is None else str(diagnostic.location),
            "subject": diagnostic.subject,
        }
        for diagnostic in result.diagnostics
    ]


def finding_json(finding: Finding) -> dict[str, Any]:
    """Return a finding, with everything that justifies it, as plain JSON data.

    The message is snapshotted alongside the verdict because a rule that reaches
    the right conclusion for a newly wrong reason is exactly the regression these
    files exist to catch. So is the fingerprint: it is what stops a rebased pull
    request growing a second copy of every comment.
    """
    return {
        "rule_id": finding.rule_id,
        "verdict": finding.verdict.value,
        "severity": finding.severity.value,
        "claim": {
            "kind": finding.claim.kind.value,
            "subject": finding.claim.subject,
            "location": str(finding.claim.location),
            "target": finding.claim.target,
            "asserted_value": finding.claim.asserted_value,
        },
        "message": finding.message,
        "evidence": [
            {
                "summary": item.summary,
                "location": str(item.location),
                "expected": item.expected,
                "actual": item.actual,
            }
            for item in finding.evidence
        ],
        "changes": [change_json(change) for change in finding.changes],
        "fingerprint": finding.fingerprint,
    }


def findings_json(result: VerificationResult) -> list[dict[str, Any]]:
    """Return every finding one verification pass produced."""
    return [finding_json(finding) for finding in result]


def read_golden(name: str, *, root: Path = GOLDEN_ROOT) -> Sequence[dict[str, Any]]:
    """Return the recorded snapshot called ``name``."""
    loaded: Sequence[dict[str, Any]] = json.loads((root / name).read_text(encoding="utf-8"))
    return loaded


def write_golden(name: str, payload: Sequence[dict[str, Any]], *, root: Path = GOLDEN_ROOT) -> None:
    """Overwrite the snapshot called ``name``. Used only by the regenerator.

    Newlines are written literally: development happens on Windows and CI runs
    on Linux, and a snapshot that changes line endings depending on who
    regenerated it is a diff nobody can read.
    """
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    (root / name).write_text(f"{text}\n", encoding="utf-8", newline="\n")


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
