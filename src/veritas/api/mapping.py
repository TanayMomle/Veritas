"""Domain objects in, wire shapes out. The only module that does this.

Every function here is a projection: one DTO field per model attribute, and no
branch that decides anything. If a value is not on the model it is not on the
wire, and the exceptions to that rule are all of one kind - a *rendering* the
model already knows how to produce (``str(location)``, ``Finding.describe``,
``Signature.render``), sent so the dashboard and the CLI cite a line the same
way instead of two client-side re-implementations drifting apart.

Concentrating it here is what makes "the dashboard computes nothing" checkable
rather than asserted: there is one file to read, and an architecture test proves
no other module in :mod:`veritas.api` imports the verification, code or docs
engines at all.

**Finding identity is ``{analysis_id}:{fingerprint}``.**
:attr:`~veritas.core.models.findings.Finding.fingerprint` is stable and
line-independent but repeats across runs by design - it is what lets a
pull-request comment be updated rather than duplicated. Qualifying it with the
run is what makes a finding addressable in a URL without inventing a surrogate
key.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from veritas.analysis.diagnostics import Diagnostic
from veritas.analysis.storage import AnalysisSummary, RepositorySummary, StoredAnalysis
from veritas.api.schemas.analysis import (
    AnalysisDetailOut,
    AnalysisSummaryOut,
    CountsOut,
    DiagnosticOut,
    StatsOut,
    TargetOut,
)
from veritas.api.schemas.common import LocationOut
from veritas.api.schemas.findings import (
    ChangeOut,
    ClaimOut,
    EvidenceOut,
    FindingOut,
    FindingRowOut,
    ParameterOut,
    SignatureOut,
    SuggestedFixOut,
)
from veritas.api.schemas.repositories import RepositoryOut
from veritas.core.models.analysis import AnalysisStats, AnalysisTarget
from veritas.core.models.changes import SemanticChange
from veritas.core.models.claims import Claim
from veritas.core.models.findings import Evidence, Finding, Severity, SuggestedFix, Verdict
from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import Parameter, Signature

__all__ = [
    "FINDING_ID_SEPARATOR",
    "counts_out",
    "detail_out",
    "diagnostic_out",
    "finding_id",
    "finding_out",
    "location_out",
    "parse_finding_id",
    "repository_out",
    "row_out",
    "rows_out",
    "stats_out",
    "summary_out",
    "target_out",
]

#: Separates the run from the finding in an addressable identifier. A colon,
#: because neither half can contain one - both are hex digests or derived from
#: them - so splitting is unambiguous.
FINDING_ID_SEPARATOR = ":"

#: Findings shown on an analysis detail page before the table is opened.
TOP_FINDINGS = 5


def finding_id(analysis_id: str, fingerprint: str) -> str:
    """Return the identifier one finding is addressed by."""
    return f"{analysis_id}{FINDING_ID_SEPARATOR}{fingerprint}"


def parse_finding_id(value: str) -> tuple[str, str] | None:
    """Return ``(analysis_id, fingerprint)``, or ``None`` if it is not one.

    Returning ``None`` rather than raising keeps the decision about what a
    malformed identifier means - a 404 or a 422 - with the router, which is the
    layer that knows about HTTP.
    """
    analysis_id, separator, fingerprint = value.partition(FINDING_ID_SEPARATOR)
    if not separator or not analysis_id or not fingerprint:
        return None
    return analysis_id, fingerprint


def location_out(location: SourceLocation) -> LocationOut:
    """Return a place in the repository."""
    return LocationOut(
        path=str(location.path),
        start_line=location.start_line,
        end_line=location.end_line,
        start_column=location.start_column,
        end_column=location.end_column,
        label=str(location),
    )


def target_out(target: AnalysisTarget) -> TargetOut:
    """Return what was analysed."""
    return TargetOut(
        repository=target.repository,
        head_revision=target.head_revision,
        base_revision=target.base_revision,
        is_incremental=target.is_incremental,
        label=str(target),
    )


def stats_out(stats: AnalysisStats) -> StatsOut:
    """Return the coverage counters."""
    return StatsOut(
        files_scanned=stats.files_scanned,
        files_skipped=stats.files_skipped,
        parse_failures=stats.parse_failures,
        symbols_indexed=stats.symbols_indexed,
        documents_scanned=stats.documents_scanned,
        claims_extracted=stats.claims_extracted,
    )


def counts_out(verdicts: Mapping[Verdict, int], severities: Mapping[Severity, int]) -> CountsOut:
    """Return the verdict and severity counters, zeroes included."""
    return CountsOut(
        by_verdict={verdict.value: count for verdict, count in verdicts.items()},
        by_severity={severity.value: count for severity, count in severities.items()},
    )


def diagnostic_out(diagnostic: Diagnostic) -> DiagnosticOut:
    """Return one thing the engine could not inspect."""
    return DiagnosticOut(
        code=diagnostic.code.value,
        message=diagnostic.message,
        subject=diagnostic.subject,
        location=None if diagnostic.location is None else location_out(diagnostic.location),
    )


def summary_out(summary: AnalysisSummary) -> AnalysisSummaryOut:
    """Return one history row."""
    return AnalysisSummaryOut(
        analysis_id=summary.analysis_id,
        target=target_out(summary.target),
        started_at=summary.started_at,
        finished_at=summary.finished_at,
        duration_seconds=summary.duration_seconds,
        schema_version=summary.schema_version,
        stats=stats_out(summary.stats),
        counts=counts_out(summary.verdict_counts, summary.severity_counts),
        finding_count=summary.finding_count,
        diagnostic_count=summary.diagnostic_count,
        broken_count=summary.broken_count,
    )


def detail_out(stored: StoredAnalysis) -> AnalysisDetailOut:
    """Return one analysis, with everything it could not see."""
    summary = stored.summary
    actionable = [finding for finding in stored.findings if finding.is_actionable]
    return AnalysisDetailOut(
        analysis_id=summary.analysis_id,
        target=target_out(summary.target),
        started_at=summary.started_at,
        finished_at=summary.finished_at,
        duration_seconds=summary.duration_seconds,
        schema_version=summary.schema_version,
        stats=stats_out(summary.stats),
        counts=counts_out(summary.verdict_counts, summary.severity_counts),
        finding_count=summary.finding_count,
        diagnostic_count=summary.diagnostic_count,
        broken_count=summary.broken_count,
        diagnostics=[diagnostic_out(item) for item in stored.diagnostics],
        # The report is already in presentation order - most severe and most
        # certain first - so the head of the actionable findings is the head of
        # the list a reader would see.
        top_findings=[
            row_out(summary.analysis_id, finding) for finding in actionable[:TOP_FINDINGS]
        ],
    )


def repository_out(summary: RepositorySummary) -> RepositoryOut:
    """Return one repository the store has seen."""
    return RepositoryOut(
        repository=summary.repository,
        analysis_count=summary.analysis_count,
        latest=summary_out(summary.latest.summary),
    )


def row_out(analysis_id: str, finding: Finding) -> FindingRowOut:
    """Return one row of a findings table."""
    return FindingRowOut(
        id=finding_id(analysis_id, finding.fingerprint),
        analysis_id=analysis_id,
        fingerprint=finding.fingerprint,
        rule_id=finding.rule_id,
        verdict=finding.verdict.value,
        severity=finding.severity.value,
        message=finding.message,
        is_actionable=finding.is_actionable,
        claim_kind=finding.claim.kind.value,
        subject=finding.claim.subject,
        path=str(finding.claim.location.path),
        start_line=finding.claim.location.start_line,
        location_label=str(finding.claim.location),
        evidence_count=len(finding.evidence),
        change_count=len(finding.changes),
        has_suggested_fix=finding.suggested_fix is not None,
    )


def finding_out(analysis_id: str, finding: Finding) -> FindingOut:
    """Return one finding, whole."""
    return FindingOut(
        id=finding_id(analysis_id, finding.fingerprint),
        analysis_id=analysis_id,
        fingerprint=finding.fingerprint,
        rule_id=finding.rule_id,
        verdict=finding.verdict.value,
        severity=finding.severity.value,
        message=finding.message,
        is_actionable=finding.is_actionable,
        claim=_claim_out(finding.claim),
        evidence=[_evidence_out(item) for item in finding.evidence],
        changes=[_change_out(item) for item in finding.changes],
        suggested_fix=_fix_out(finding.suggested_fix),
    )


def _claim_out(claim: Claim) -> ClaimOut:
    return ClaimOut(
        kind=claim.kind.value,
        subject=claim.subject,
        target=claim.target,
        asserted_value=claim.asserted_value,
        asserted_signature=_signature_out(claim.asserted_signature),
        raw_text=claim.raw_text,
        confidence=claim.confidence,
        is_deterministic=claim.is_deterministic,
        location=location_out(claim.location),
        describes=claim.describe(),
    )


def _evidence_out(evidence: Evidence) -> EvidenceOut:
    return EvidenceOut(
        summary=evidence.summary,
        expected=evidence.expected,
        actual=evidence.actual,
        location=location_out(evidence.location),
        describes=evidence.describe(),
    )


def _change_out(change: SemanticChange) -> ChangeOut:
    return ChangeOut(
        kind=change.kind.value,
        qualified_name=change.qualified_name,
        target=change.target,
        before=change.before,
        after=change.after,
        previous_qualified_name=change.previous_qualified_name,
        is_breaking=change.is_breaking,
        location=None if change.location is None else location_out(change.location),
        describes=change.describe(),
    )


def _fix_out(fix: SuggestedFix | None) -> SuggestedFixOut | None:
    if fix is None:
        return None
    return SuggestedFixOut(
        original=fix.original,
        replacement=fix.replacement,
        rationale=fix.rationale,
        location=location_out(fix.location),
    )


def _signature_out(signature: Signature | None) -> SignatureOut | None:
    if signature is None:
        return None
    return SignatureOut(
        parameters=[_parameter_out(item) for item in signature.parameters],
        return_annotation=signature.return_annotation,
        is_async=signature.is_async,
        rendered=signature.render(),
    )


def _parameter_out(parameter: Parameter) -> ParameterOut:
    return ParameterOut(
        name=parameter.name,
        kind=parameter.kind.value,
        position=parameter.position,
        annotation=parameter.annotation,
        default=parameter.default,
    )


def rows_out(analysis_id: str, findings: Sequence[Finding]) -> list[FindingRowOut]:
    """Return a page of findings-table rows."""
    return [row_out(analysis_id, finding) for finding in findings]
