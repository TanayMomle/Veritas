"""The report a machine reads.

This is the first wire format Veritas has, and it is deliberately a *projection
of the models*: every key is one attribute, no key is computed here, and nothing
is filtered. A consumer gets the abstentions and the diagnostics as well as the
breaks, because a gate that decides what to do with them needs to see them - the
choice of what a human is shown belongs to the text renderer alone.

``schema_version`` is the report's own, so a consumer can refuse a shape it does
not understand rather than misread it.

Named ``json_report`` rather than ``json`` so the module does not shadow the
standard library one it uses.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from veritas.analysis.diagnostics import Diagnostic
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.core.models.analysis import AnalysisReport, AnalysisStats, AnalysisTarget
from veritas.core.models.changes import SemanticChange
from veritas.core.models.claims import Claim
from veritas.core.models.findings import Evidence, Finding, SuggestedFix
from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import Signature

__all__ = ["JsonRenderer", "outcome_json"]


@dataclass(frozen=True, slots=True)
class JsonRenderer:
    """Renders an outcome as one JSON document."""

    indent: int = 2

    def render(self, outcome: AnalysisOutcome) -> str:
        """Return the whole outcome as JSON, newline-terminated."""
        document = json.dumps(outcome_json(outcome), indent=self.indent, ensure_ascii=False)
        return f"{document}\n"


def outcome_json(outcome: AnalysisOutcome) -> dict[str, Any]:
    """Return the outcome as plain JSON data."""
    report = outcome.report
    return {
        "schema_version": report.schema_version,
        "target": _target(report.target),
        "started_at": report.started_at.isoformat(),
        "finished_at": report.finished_at.isoformat(),
        "duration_seconds": report.duration_seconds,
        "stats": _stats(report.stats),
        "counts": _counts(report),
        "findings": [_finding(finding) for finding in report.findings],
        "diagnostics": [_diagnostic(diagnostic) for diagnostic in outcome.diagnostics],
    }


def _target(target: AnalysisTarget) -> dict[str, Any]:
    return {
        "repository": target.repository,
        "head_revision": target.head_revision,
        "base_revision": target.base_revision,
        "is_incremental": target.is_incremental,
    }


def _stats(stats: AnalysisStats) -> dict[str, int]:
    return {
        "files_scanned": stats.files_scanned,
        "files_skipped": stats.files_skipped,
        "parse_failures": stats.parse_failures,
        "symbols_indexed": stats.symbols_indexed,
        "documents_scanned": stats.documents_scanned,
        "claims_extracted": stats.claims_extracted,
    }


def _counts(report: AnalysisReport) -> dict[str, dict[str, int]]:
    return {
        "by_verdict": {verdict.value: count for verdict, count in report.verdict_counts.items()},
        "by_severity": {
            severity.value: count for severity, count in report.severity_counts.items()
        },
    }


def _finding(finding: Finding) -> dict[str, Any]:
    return {
        "rule_id": finding.rule_id,
        "verdict": finding.verdict.value,
        "severity": finding.severity.value,
        "message": finding.message,
        "fingerprint": finding.fingerprint,
        "is_actionable": finding.is_actionable,
        "claim": _claim(finding.claim),
        "evidence": [_evidence(item) for item in finding.evidence],
        "changes": [_change(change) for change in finding.changes],
        "suggested_fix": _suggested_fix(finding.suggested_fix),
    }


def _claim(claim: Claim) -> dict[str, Any]:
    return {
        "kind": claim.kind.value,
        "subject": claim.subject,
        "target": claim.target,
        "asserted_value": claim.asserted_value,
        "asserted_signature": _signature(claim.asserted_signature),
        "raw_text": claim.raw_text,
        "confidence": claim.confidence,
        "location": _location(claim.location),
    }


def _evidence(evidence: Evidence) -> dict[str, Any]:
    return {
        "summary": evidence.summary,
        "expected": evidence.expected,
        "actual": evidence.actual,
        "location": _location(evidence.location),
    }


def _change(change: SemanticChange) -> dict[str, Any]:
    return {
        "kind": change.kind.value,
        "qualified_name": change.qualified_name,
        "target": change.target,
        "before": change.before,
        "after": change.after,
        "previous_qualified_name": change.previous_qualified_name,
        "is_breaking": change.is_breaking,
        "location": None if change.location is None else _location(change.location),
    }


def _suggested_fix(fix: SuggestedFix | None) -> dict[str, Any] | None:
    if fix is None:
        return None
    return {
        "original": fix.original,
        "replacement": fix.replacement,
        "rationale": fix.rationale,
        "location": _location(fix.location),
    }


def _signature(signature: Signature | None) -> dict[str, Any] | None:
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


def _diagnostic(diagnostic: Diagnostic) -> dict[str, Any]:
    return {
        "code": diagnostic.code.value,
        "message": diagnostic.message,
        "subject": diagnostic.subject,
        "location": None if diagnostic.location is None else _location(diagnostic.location),
    }


def _location(location: SourceLocation) -> dict[str, Any]:
    return {
        "path": str(location.path),
        "start_line": location.start_line,
        "end_line": location.end_line,
    }
