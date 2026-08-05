"""Builders for domain objects used across the test suite.

Tests should state only the field under examination. Everything else comes from
here, so a new required field on a model is a one-line change rather than a
sweep through every test file.
"""

from __future__ import annotations

from datetime import UTC, datetime

from veritas.core.models import (
    AnalysisReport,
    AnalysisStats,
    AnalysisTarget,
    ChangeKind,
    Claim,
    ClaimKind,
    Evidence,
    Finding,
    Parameter,
    ParameterKind,
    SemanticChange,
    Severity,
    Signature,
    SourceLocation,
    Symbol,
    SymbolKind,
    Verdict,
)


def make_parameter(
    name: str = "url",
    kind: ParameterKind = ParameterKind.POSITIONAL_OR_KEYWORD,
    position: int = 0,
    annotation: str | None = None,
    default: str | None = None,
) -> Parameter:
    return Parameter(
        name=name, kind=kind, position=position, annotation=annotation, default=default
    )


def make_signature(*parameters: Parameter, returns: str | None = None) -> Signature:
    return Signature(parameters=parameters, return_annotation=returns)


def make_symbol(
    qualified_name: str = "mypkg.client.Client.fetch",
    kind: SymbolKind = SymbolKind.METHOD,
    signature: Signature | None = None,
    value: str | None = None,
    line: int = 10,
    path: str = "src/mypkg/client.py",
) -> Symbol:
    return Symbol(
        qualified_name=qualified_name,
        kind=kind,
        location=SourceLocation.at(path, line),
        signature=signature,
        value=value,
    )


def make_change(
    kind: ChangeKind = ChangeKind.PARAMETER_RENAMED,
    qualified_name: str = "mypkg.client.Client.fetch",
    target: str | None = None,
    before: str | None = None,
    after: str | None = None,
    previous_qualified_name: str | None = None,
    line: int = 10,
    path: str = "src/mypkg/client.py",
) -> SemanticChange:
    return SemanticChange(
        kind=kind,
        qualified_name=qualified_name,
        location=SourceLocation.at(path, line),
        target=target,
        before=before,
        after=after,
        previous_qualified_name=previous_qualified_name,
    )


def make_claim(
    kind: ClaimKind = ClaimKind.SYMBOL_EXISTS,
    subject: str = "mypkg.client.Client.fetch",
    raw_text: str = "Call `Client.fetch` to retrieve a document.",
    path: str = "README.md",
    line: int = 42,
    asserted_value: str | None = None,
    asserted_signature: Signature | None = None,
    target: str | None = None,
) -> Claim:
    return Claim(
        kind=kind,
        subject=subject,
        location=SourceLocation.at(path, line),
        raw_text=raw_text,
        asserted_value=asserted_value,
        asserted_signature=asserted_signature,
        target=target,
    )


def make_evidence(
    summary: str = "parameter renamed timeout -> timeout_s",
    path: str = "src/mypkg/client.py",
    line: int = 88,
    expected: str | None = None,
    actual: str | None = None,
) -> Evidence:
    return Evidence(
        summary=summary,
        location=SourceLocation.at(path, line),
        expected=expected,
        actual=actual,
    )


def make_finding(
    claim: Claim | None = None,
    verdict: Verdict = Verdict.VERIFIED_BROKEN,
    severity: Severity = Severity.HIGH,
    rule_id: str = "V001-signature-mismatch",
    message: str = "Documented signature no longer matches the code.",
    evidence: tuple[Evidence, ...] | None = None,
) -> Finding:
    resolved_evidence = (
        evidence
        if evidence is not None
        else ((make_evidence(),) if verdict is Verdict.VERIFIED_BROKEN else ())
    )
    return Finding(
        claim=claim if claim is not None else make_claim(),
        verdict=verdict,
        severity=severity,
        rule_id=rule_id,
        message=message,
        evidence=resolved_evidence,
    )


def make_report(
    findings: tuple[Finding, ...] = (),
    stats: AnalysisStats | None = None,
    repository: str = "acme/widgets",
) -> AnalysisReport:
    started = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    finished = datetime(2026, 1, 1, 12, 0, 5, tzinfo=UTC)
    return AnalysisReport.build(
        target=AnalysisTarget(repository=repository, head_revision="abc1234"),
        started_at=started,
        finished_at=finished,
        findings=findings,
        stats=stats,
    )
