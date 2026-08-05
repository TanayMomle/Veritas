"""Aggregates over stored analyses.

Everything here is a **count of findings the engine already decided**. No
statistic is a score, a grade, a trend line fitted to anything, or a projection.
The dashboard's job is to make a set of deterministic findings navigable, and a
number a reader cannot trace back to a finding would be the first thing on this
surface that nobody can check.

Two scopes travel together and they answer different questions. ``trend`` is
every stored analysis of a repository, so a reader can see whether breaks are
accumulating; ``by_rule`` and ``by_path`` describe the **latest** analysis only,
because "which rule fires most" summed across history double-counts every finding
that survived a push.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

from pydantic import Field

from veritas.api.schemas.analysis import CountsOut, StatsOut
from veritas.api.schemas.common import Schema

__all__ = ["BreakdownOut", "StatisticsOut", "TrendPointOut"]


class TrendPointOut(Schema):
    """One analysis, reduced to the numbers a chart plots."""

    analysis_id: str
    started_at: datetime
    head_revision: str | None = None
    counts: CountsOut
    stats: StatsOut
    finding_count: int
    diagnostic_count: int
    broken_count: int


class BreakdownOut(Schema):
    """How many findings share one key."""

    key: str
    total: int
    broken: int
    actionable: int


class StatisticsOut(Schema):
    """What a repository's stored analyses add up to."""

    repository: str | None = Field(
        default=None, description="`null` when the statistics cover every repository."
    )
    analysis_count: int = Field(
        description="Analyses stored for this scope. May exceed the length of `trend`, "
        "which is bounded so one request decodes a fixed number of documents."
    )
    latest_analysis_id: str | None = None
    totals: CountsOut = Field(description="Verdict and severity counts of the latest analysis.")
    coverage: StatsOut = Field(description="Coverage counters of the latest analysis.")
    by_rule: Sequence[BreakdownOut] = Field(description="Latest analysis, most findings first.")
    by_path: Sequence[BreakdownOut] = Field(description="Latest analysis, most findings first.")
    trend: Sequence[TrendPointOut] = Field(
        description="Oldest first, so a chart reads left to right."
    )
    diagnostic_codes: Mapping[str, int] = Field(
        description="Latest analysis, by code. What could not be inspected, and why."
    )
