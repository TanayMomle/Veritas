"""What one analysis run looks like on the wire.

The counters travel with every shape that names a run, at every level of detail.
That is deliberate and it is the same argument
:class:`~veritas.core.models.analysis.AnalysisStats` exists for: *zero findings*
means nothing on its own - it could mean the documentation is honest, or that one
file parsed - so a history row that showed only a finding count would be a row
that can mislead.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

from pydantic import Field

from veritas.api.schemas.common import LocationOut, Schema
from veritas.api.schemas.findings import FindingRowOut

__all__ = [
    "AnalysisDetailOut",
    "AnalysisSummaryOut",
    "CountsOut",
    "DiagnosticOut",
    "StatsOut",
    "TargetOut",
]


class TargetOut(Schema):
    """What was analysed."""

    repository: str
    head_revision: str | None = None
    base_revision: str | None = None
    is_incremental: bool = Field(
        description="Whether two revisions were compared. When false, the two rules "
        "that need change evidence abstained and no finding can name its cause."
    )
    label: str = Field(description="How a report names this target.")


class StatsOut(Schema):
    """Coverage counters for one run.

    File counters describe the code pass and document counters the documentation
    pass; they are not summed, because both passes read every `.py` file.
    """

    files_scanned: int
    files_skipped: int
    parse_failures: int
    symbols_indexed: int
    documents_scanned: int
    claims_extracted: int


class CountsOut(Schema):
    """Findings per verdict and per severity, including the zeroes."""

    by_verdict: Mapping[str, int]
    by_severity: Mapping[str, int]


class DiagnosticOut(Schema):
    """One thing the engine could not inspect, and where."""

    code: str
    message: str
    subject: str | None = None
    location: LocationOut | None = None


class AnalysisSummaryOut(Schema):
    """One row of the history: what ran, when, and what it found."""

    analysis_id: str
    target: TargetOut
    started_at: datetime
    finished_at: datetime
    duration_seconds: float
    schema_version: int
    stats: StatsOut
    counts: CountsOut
    finding_count: int
    diagnostic_count: int
    broken_count: int


class AnalysisDetailOut(Schema):
    """One analysis, with everything it could not see.

    ``diagnostics`` is never omitted or truncated. A consumer that took the
    findings alone would be unable to tell honest documentation from a
    repository nobody could read, which is the failure the diagnostics exist to
    prevent (`docs/adr/0007-cli-report-surface.md`).
    """

    analysis_id: str
    target: TargetOut
    started_at: datetime
    finished_at: datetime
    duration_seconds: float
    schema_version: int
    stats: StatsOut
    counts: CountsOut
    finding_count: int
    diagnostic_count: int
    broken_count: int
    diagnostics: Sequence[DiagnosticOut]
    top_findings: Sequence[FindingRowOut] = Field(
        description="The most severe actionable findings, for a detail page that "
        "should not have to fetch the table to say anything."
    )
