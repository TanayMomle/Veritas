"""The document one analysis is stored as.

Veritas already had two serialisations of overlapping objects when this phase
began - ``tests.golden`` for the snapshots and ``veritas.cli.render.json_report``
for the product's wire format - and the progress register calls that debt item
23. This is a third, and it exists because the layer rule leaves no alternative:
:mod:`veritas.api` and this adapter may not import :mod:`veritas.cli`, exactly as
``adapters`` may not import it for the renderers of debt item 28.

What makes this one different, and what pays for it: **it round-trips.**
``decode(encode(outcome)) == outcome`` is asserted over the golden outcome, so
every field is provably carried - including the columns
:mod:`veritas.cli.render.json_report` drops, because a lossy wire format is a
choice and a lossy store is a bug.

Two version numbers travel with every document and they answer different
questions. ``document_version`` is this encoding's: bumped when the *shape*
changes. ``schema_version`` is the report's own
(:data:`~veritas.core.models.analysis.REPORT_SCHEMA_VERSION`): bumped when what a
report *means* changes. A reader that understands the shape can still refuse the
meaning.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import PurePosixPath
from typing import Any, Final, TypeVar

from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.core.models.analysis import AnalysisReport, AnalysisStats, AnalysisTarget
from veritas.core.models.changes import ChangeKind, SemanticChange
from veritas.core.models.claims import Claim, ClaimKind
from veritas.core.models.findings import Evidence, Finding, Severity, SuggestedFix, Verdict
from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import Parameter, ParameterKind, Signature
from veritas.shared.errors import DomainValidationError, StorageError

__all__ = ["DOCUMENT_VERSION", "decode_outcome", "encode_outcome"]

#: The shape of the stored document. Bumped when a field is added, removed or
#: renamed - never when a value's meaning changes, which is the report's own
#: ``schema_version``.
DOCUMENT_VERSION: Final = 1

_T = TypeVar("_T")


def encode_outcome(outcome: AnalysisOutcome) -> dict[str, Any]:
    """Return ``outcome`` as plain JSON data, losing nothing."""
    report = outcome.report
    return {
        "document_version": DOCUMENT_VERSION,
        "schema_version": report.schema_version,
        "target": {
            "repository": report.target.repository,
            "head_revision": report.target.head_revision,
            "base_revision": report.target.base_revision,
        },
        "started_at": report.started_at.isoformat(),
        "finished_at": report.finished_at.isoformat(),
        "stats": {
            "files_scanned": report.stats.files_scanned,
            "files_skipped": report.stats.files_skipped,
            "parse_failures": report.stats.parse_failures,
            "symbols_indexed": report.stats.symbols_indexed,
            "documents_scanned": report.stats.documents_scanned,
            "claims_extracted": report.stats.claims_extracted,
        },
        "findings": [_encode_finding(finding) for finding in report.findings],
        "diagnostics": [_encode_diagnostic(diagnostic) for diagnostic in outcome.diagnostics],
    }


def decode_outcome(document: object) -> AnalysisOutcome:
    """Return the outcome ``document`` was encoded from.

    Raises:
        StorageError: If the document is not a shape this codec understands, or
            if a value in it does not satisfy a domain invariant. A stored row
            that cannot become a valid outcome is corruption, and reporting it
            as such is better than serving half a report.
    """
    version = document.get("document_version") if isinstance(document, dict) else None
    if version != DOCUMENT_VERSION:
        raise StorageError(
            "Stored analysis was written by a different codec",
            found=version,
            expected=DOCUMENT_VERSION,
        )
    try:
        return _decode(_mapping(document, "document"))
    except (DomainValidationError, KeyError, TypeError, ValueError) as error:
        raise StorageError("Stored analysis could not be read", reason=str(error)) from error


def _decode(data: dict[str, Any]) -> AnalysisOutcome:
    """Return the outcome, assuming the document version already matched."""
    target = _mapping(data["target"], "target")
    report = AnalysisReport(
        target=AnalysisTarget(
            repository=_text(target["repository"]),
            head_revision=_optional_text(target.get("head_revision")),
            base_revision=_optional_text(target.get("base_revision")),
        ),
        started_at=_moment(data["started_at"]),
        finished_at=_moment(data["finished_at"]),
        findings=tuple(_decode_finding(item) for item in _sequence(data["findings"], "findings")),
        stats=_decode_stats(_mapping(data["stats"], "stats")),
        schema_version=_integer(data["schema_version"]),
    )
    diagnostics = tuple(
        _decode_diagnostic(item) for item in _sequence(data["diagnostics"], "diagnostics")
    )
    return AnalysisOutcome(report=report, diagnostics=diagnostics)


def _encode_finding(finding: Finding) -> dict[str, Any]:
    return {
        "rule_id": finding.rule_id,
        "verdict": finding.verdict.value,
        "severity": finding.severity.value,
        "message": finding.message,
        # Derived, never supplied on the way back in. Stored so a corrupted or
        # re-fingerprinted row is caught rather than silently serving findings
        # under identifiers no saved link resolves to.
        "fingerprint": finding.fingerprint,
        "claim": _encode_claim(finding.claim),
        "evidence": [_encode_evidence(item) for item in finding.evidence],
        "changes": [_encode_change(item) for item in finding.changes],
        "suggested_fix": _encode_fix(finding.suggested_fix),
    }


def _decode_finding(document: object) -> Finding:
    data = _mapping(document, "finding")
    finding = Finding(
        claim=_decode_claim(data["claim"]),
        verdict=Verdict(_text(data["verdict"])),
        severity=Severity(_text(data["severity"])),
        rule_id=_text(data["rule_id"]),
        message=_text(data["message"]),
        evidence=tuple(_decode_evidence(item) for item in _sequence(data["evidence"], "evidence")),
        changes=tuple(_decode_change(item) for item in _sequence(data["changes"], "changes")),
        suggested_fix=_decode_fix(data.get("suggested_fix")),
    )
    stored = _text(data["fingerprint"])
    if finding.fingerprint != stored:
        raise StorageError(
            "Stored finding does not match the identity it was saved under",
            rule_id=finding.rule_id,
            stored=stored,
            derived=finding.fingerprint,
        )
    return finding


def _encode_claim(claim: Claim) -> dict[str, Any]:
    return {
        "kind": claim.kind.value,
        "subject": claim.subject,
        "location": _encode_location(claim.location),
        "raw_text": claim.raw_text,
        "asserted_value": claim.asserted_value,
        "asserted_signature": _encode_signature(claim.asserted_signature),
        "target": claim.target,
        "confidence": claim.confidence,
    }


def _decode_claim(document: object) -> Claim:
    data = _mapping(document, "claim")
    return Claim(
        kind=ClaimKind(_text(data["kind"])),
        subject=_text(data["subject"]),
        location=_decode_location(data["location"]),
        raw_text=_text(data["raw_text"]),
        asserted_value=_optional_text(data.get("asserted_value")),
        asserted_signature=_decode_signature(data.get("asserted_signature")),
        target=_optional_text(data.get("target")),
        confidence=float(_number(data["confidence"])),
    )


def _encode_evidence(evidence: Evidence) -> dict[str, Any]:
    return {
        "summary": evidence.summary,
        "location": _encode_location(evidence.location),
        "expected": evidence.expected,
        "actual": evidence.actual,
    }


def _decode_evidence(document: object) -> Evidence:
    data = _mapping(document, "evidence")
    return Evidence(
        summary=_text(data["summary"]),
        location=_decode_location(data["location"]),
        expected=_optional_text(data.get("expected")),
        actual=_optional_text(data.get("actual")),
    )


def _encode_change(change: SemanticChange) -> dict[str, Any]:
    return {
        "kind": change.kind.value,
        "qualified_name": change.qualified_name,
        "location": None if change.location is None else _encode_location(change.location),
        "target": change.target,
        "before": change.before,
        "after": change.after,
        "previous_qualified_name": change.previous_qualified_name,
    }


def _decode_change(document: object) -> SemanticChange:
    data = _mapping(document, "change")
    raw_location = data.get("location")
    return SemanticChange(
        kind=ChangeKind(_text(data["kind"])),
        qualified_name=_text(data["qualified_name"]),
        location=None if raw_location is None else _decode_location(raw_location),
        target=_optional_text(data.get("target")),
        before=_optional_text(data.get("before")),
        after=_optional_text(data.get("after")),
        previous_qualified_name=_optional_text(data.get("previous_qualified_name")),
    )


def _encode_fix(fix: SuggestedFix | None) -> dict[str, Any] | None:
    if fix is None:
        return None
    return {
        "location": _encode_location(fix.location),
        "original": fix.original,
        "replacement": fix.replacement,
        "rationale": fix.rationale,
    }


def _decode_fix(document: object) -> SuggestedFix | None:
    if document is None:
        return None
    data = _mapping(document, "suggested_fix")
    return SuggestedFix(
        location=_decode_location(data["location"]),
        original=_text(data["original"]),
        replacement=_text(data["replacement"]),
        rationale=_text(data["rationale"]),
    )


def _encode_signature(signature: Signature | None) -> dict[str, Any] | None:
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


def _decode_signature(document: object) -> Signature | None:
    if document is None:
        return None
    data = _mapping(document, "signature")
    return Signature(
        parameters=tuple(
            _decode_parameter(item) for item in _sequence(data["parameters"], "parameters")
        ),
        return_annotation=_optional_text(data.get("return_annotation")),
        is_async=bool(data["is_async"]),
    )


def _decode_parameter(document: object) -> Parameter:
    data = _mapping(document, "parameter")
    return Parameter(
        name=_text(data["name"]),
        kind=ParameterKind(_text(data["kind"])),
        position=_integer(data["position"]),
        annotation=_optional_text(data.get("annotation")),
        default=_optional_text(data.get("default")),
    )


def _encode_diagnostic(diagnostic: Diagnostic) -> dict[str, Any]:
    return {
        "code": diagnostic.code.value,
        "message": diagnostic.message,
        "location": None if diagnostic.location is None else _encode_location(diagnostic.location),
        "subject": diagnostic.subject,
    }


def _decode_diagnostic(document: object) -> Diagnostic:
    data = _mapping(document, "diagnostic")
    raw_location = data.get("location")
    return Diagnostic(
        code=DiagnosticCode(_text(data["code"])),
        message=_text(data["message"]),
        location=None if raw_location is None else _decode_location(raw_location),
        subject=_optional_text(data.get("subject")),
    )


def _encode_location(location: SourceLocation) -> dict[str, Any]:
    return {
        "path": str(location.path),
        "start_line": location.start_line,
        "end_line": location.end_line,
        "start_column": location.start_column,
        "end_column": location.end_column,
    }


def _decode_location(document: object) -> SourceLocation:
    data = _mapping(document, "location")
    return SourceLocation(
        path=PurePosixPath(_text(data["path"])),
        start_line=_integer(data["start_line"]),
        end_line=_integer(data["end_line"]),
        start_column=_optional_integer(data.get("start_column")),
        end_column=_optional_integer(data.get("end_column")),
    )


def _decode_stats(data: dict[str, Any]) -> AnalysisStats:
    return AnalysisStats(
        files_scanned=_integer(data["files_scanned"]),
        files_skipped=_integer(data["files_skipped"]),
        parse_failures=_integer(data["parse_failures"]),
        symbols_indexed=_integer(data["symbols_indexed"]),
        documents_scanned=_integer(data["documents_scanned"]),
        claims_extracted=_integer(data["claims_extracted"]),
    )


def _mapping(document: object, field_name: str) -> dict[str, Any]:
    """Return ``document`` as a JSON object, or say which field was not one."""
    if not isinstance(document, dict):
        raise TypeError(f"{field_name} is not a JSON object")
    return document


def _sequence(document: object, field_name: str) -> list[Any]:
    """Return ``document`` as a JSON array, or say which field was not one."""
    if not isinstance(document, list):
        raise TypeError(f"{field_name} is not a JSON array")
    return document


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError(f"expected a string, found {type(value).__name__}")
    return value


def _optional_text(value: object) -> str | None:
    return None if value is None else _text(value)


def _integer(value: object) -> int:
    # ``bool`` is an ``int`` and would pass silently; a line number of ``True``
    # is corruption, not a count.
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"expected an integer, found {type(value).__name__}")
    return value


def _optional_integer(value: object) -> int | None:
    return None if value is None else _integer(value)


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"expected a number, found {type(value).__name__}")
    return float(value)


def _moment(value: object) -> datetime:
    """Return an ISO-8601 instant, which the report requires to be aware."""
    return datetime.fromisoformat(_text(value))
