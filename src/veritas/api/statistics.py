"""Adding up findings the engine already decided.

Every number here is a count. Nothing is a score, a grade, a ratio presented as
quality, or a line fitted to anything - a statistic a reader cannot trace back to
a list of findings would be the first thing on this surface nobody can check, and
the product's whole claim is that every field can be defended.

Two scopes, and mixing them would be the easy mistake. ``trend`` spans every
stored analysis, because "are breaks accumulating" is a question about history.
``by_rule``, ``by_path`` and ``diagnostic_codes`` describe the **latest analysis
only**, because a finding that survives four pushes appears in four analyses, and
summing them would report one stale sentence as four.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Final

from veritas.analysis.storage import StoredAnalysis
from veritas.api.mapping import counts_out, stats_out
from veritas.api.schemas.statistics import BreakdownOut, StatisticsOut, TrendPointOut
from veritas.core.models.analysis import AnalysisStats
from veritas.core.models.findings import Finding, Severity, Verdict

__all__ = ["BREAKDOWN_LIMIT", "Keyed", "breakdown", "statistics_for"]

#: How a breakdown reads the value it groups a finding under.
Keyed = Callable[[Finding], str]

#: How many rows a breakdown returns. A dashboard panel, not an export.
BREAKDOWN_LIMIT: Final = 10

_EMPTY_VERDICTS: Final = dict.fromkeys(Verdict, 0)
_EMPTY_SEVERITIES: Final = dict.fromkeys(Severity, 0)


def statistics_for(
    analyses: Sequence[StoredAnalysis], *, repository: str | None, total: int | None = None
) -> StatisticsOut:
    """Return what ``analyses`` add up to.

    Args:
        analyses: Stored analyses, newest first, as the store returns them.
        repository: The repository they were selected for, or ``None`` for all.
        total: How many analyses exist, when more were stored than the trend
            covers. ``analysis_count`` is that number rather than the length of
            ``analyses``, because a page bound is this function's caller's
            decision and a reader counting runs should not see it.
    """
    if not analyses:
        return StatisticsOut(
            repository=repository,
            analysis_count=total or 0,
            latest_analysis_id=None,
            totals=counts_out(_EMPTY_VERDICTS, _EMPTY_SEVERITIES),
            coverage=stats_out(AnalysisStats()),
            by_rule=[],
            by_path=[],
            trend=[],
            diagnostic_codes={},
        )

    latest = analyses[0]
    summary = latest.summary
    return StatisticsOut(
        repository=repository,
        analysis_count=len(analyses) if total is None else total,
        latest_analysis_id=latest.analysis_id,
        totals=counts_out(summary.verdict_counts, summary.severity_counts),
        coverage=stats_out(summary.stats),
        by_rule=breakdown(latest.findings, key=lambda finding: finding.rule_id),
        by_path=breakdown(latest.findings, key=lambda finding: str(finding.claim.location.path)),
        # Reversed so a chart reads left to right in time; the store's order is
        # newest first because a list reads top down.
        trend=[_point(stored) for stored in reversed(analyses)],
        diagnostic_codes=_diagnostic_codes(latest),
    )


def breakdown(
    findings: Sequence[Finding],
    *,
    key: Keyed,
    limit: int = BREAKDOWN_LIMIT,
) -> list[BreakdownOut]:
    """Return the ``limit`` most common values of ``key``, most findings first.

    Ties break on the key itself, so two rules with the same count always appear
    in the same order - a panel that reshuffles between refreshes reads as
    changing data.
    """
    totals: dict[str, list[int]] = {}
    for finding in findings:
        counters = totals.setdefault(key(finding), [0, 0, 0])
        counters[0] += 1
        counters[1] += 1 if finding.verdict is Verdict.VERIFIED_BROKEN else 0
        counters[2] += 1 if finding.is_actionable else 0
    ordered = sorted(totals.items(), key=lambda item: (-item[1][0], item[0]))
    return [
        BreakdownOut(key=name, total=counters[0], broken=counters[1], actionable=counters[2])
        for name, counters in ordered[:limit]
    ]


def _point(stored: StoredAnalysis) -> TrendPointOut:
    """Return one analysis reduced to the numbers a chart plots."""
    summary = stored.summary
    return TrendPointOut(
        analysis_id=summary.analysis_id,
        started_at=summary.started_at,
        head_revision=summary.target.head_revision,
        counts=counts_out(summary.verdict_counts, summary.severity_counts),
        stats=stats_out(summary.stats),
        finding_count=summary.finding_count,
        diagnostic_count=summary.diagnostic_count,
        broken_count=summary.broken_count,
    )


def _diagnostic_codes(stored: StoredAnalysis) -> dict[str, int]:
    """Return how often each reason for reduced coverage occurred."""
    counts: dict[str, int] = {}
    for diagnostic in stored.diagnostics:
        counts[diagnostic.code.value] = counts.get(diagnostic.code.value, 0) + 1
    return dict(sorted(counts.items()))
