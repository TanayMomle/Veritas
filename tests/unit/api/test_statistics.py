"""Aggregates: counts only, and the two scopes kept apart."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from tests.api import broken, make_diagnostic, make_outcome, unverifiable
from veritas.adapters.storage import InMemoryOutcomeStore
from veritas.analysis.diagnostics import DiagnosticCode
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.analysis.storage import StoredAnalysis
from veritas.api.statistics import BREAKDOWN_LIMIT, breakdown, statistics_for

START = datetime(2026, 8, 5, 9, 0, tzinfo=UTC)


def history(*outcomes: AnalysisOutcome) -> tuple[StoredAnalysis, ...]:
    """Return stored analyses newest first, as the store hands them over."""
    store = InMemoryOutcomeStore()
    for outcome in outcomes:
        store.save(outcome)
    return store.list_analyses().items


class TestEmpty:
    def test_no_analyses_is_an_answer_rather_than_an_error(self):
        out = statistics_for((), repository="acme/widgets")
        assert out.analysis_count == 0
        assert out.latest_analysis_id is None

    def test_the_counters_are_present_and_zero(self):
        out = statistics_for((), repository=None)
        assert out.totals.by_verdict["verified_broken"] == 0
        assert out.coverage.files_scanned == 0


class TestScopes:
    def test_the_trend_spans_every_analysis(self):
        stored = history(
            make_outcome(started_at=START, findings=(broken(),)),
            make_outcome(started_at=START + timedelta(minutes=1)),
        )
        assert len(statistics_for(stored, repository=None).trend) == 2

    def test_the_trend_reads_oldest_first(self):
        stored = history(
            make_outcome(started_at=START),
            make_outcome(started_at=START + timedelta(minutes=1)),
        )
        moments = [point.started_at for point in statistics_for(stored, repository=None).trend]
        assert moments == sorted(moments)

    def test_the_breakdowns_describe_only_the_latest_analysis(self):
        """A finding that survives a push must not be counted twice."""
        finding = broken()
        stored = history(
            make_outcome(started_at=START, findings=(finding,)),
            make_outcome(started_at=START + timedelta(minutes=1), findings=(finding,)),
        )
        out = statistics_for(stored, repository=None)
        assert out.by_rule[0].total == 1
        assert len(out.trend) == 2

    def test_the_totals_are_the_latest_analysis(self):
        stored = history(
            make_outcome(started_at=START, findings=(broken(), unverifiable())),
            make_outcome(started_at=START + timedelta(minutes=1), findings=(broken(),)),
        )
        out = statistics_for(stored, repository=None)
        assert out.totals.by_verdict["verified_broken"] == 1
        assert out.totals.by_verdict["unverifiable"] == 0


class TestBreakdowns:
    def test_it_counts_by_rule(self):
        stored = history(
            make_outcome(
                findings=(
                    broken(rule_id="V001-signature-mismatch"),
                    broken(rule_id="V001-signature-mismatch", path="docs/a.md"),
                    unverifiable(rule_id="V000-unverifiable"),
                )
            )
        )
        by_rule = {item.key: item.total for item in statistics_for(stored, repository=None).by_rule}
        assert by_rule == {"V001-signature-mismatch": 2, "V000-unverifiable": 1}

    def test_it_counts_broken_and_actionable_separately(self):
        findings = (broken(), unverifiable(path="README.md", line=9))
        stored = history(make_outcome(findings=findings))
        by_path = {
            item.key: (item.total, item.broken, item.actionable)
            for item in statistics_for(stored, repository=None).by_path
        }
        assert by_path["README.md"] == (2, 1, 1)

    def test_ties_break_on_the_key_so_a_panel_does_not_reshuffle(self):
        findings = (
            broken(rule_id="V002-parameter-missing"),
            broken(rule_id="V001-signature-mismatch", path="docs/a.md"),
        )
        rows = breakdown(findings, key=lambda finding: finding.rule_id)
        assert [item.key for item in rows] == [
            "V001-signature-mismatch",
            "V002-parameter-missing",
        ]

    def test_it_returns_a_panel_not_an_export(self):
        findings = tuple(
            broken(rule_id=f"V{index:03d}-rule", path=f"docs/{index}.md")
            for index in range(1, BREAKDOWN_LIMIT + 5)
        )
        rows = breakdown(findings, key=lambda finding: finding.rule_id)
        assert len(rows) == BREAKDOWN_LIMIT


class TestCoverage:
    def test_it_reports_why_coverage_was_reduced(self):
        stored = history(
            make_outcome(
                diagnostics=(
                    make_diagnostic(),
                    make_diagnostic(DiagnosticCode.PARSE_FAILED, "Another syntax error"),
                    make_diagnostic(DiagnosticCode.FILE_TOO_LARGE, "Too big"),
                )
            )
        )
        assert statistics_for(stored, repository=None).diagnostic_codes == {
            "file_too_large": 1,
            "parse_failed": 2,
        }

    def test_it_carries_the_repository_it_was_asked_about(self):
        assert statistics_for((), repository="acme/widgets").repository == "acme/widgets"


class TestCountingStoredRuns:
    """The trend is bounded; the count of stored runs must not be."""

    def test_it_reports_the_stored_total_rather_than_the_window(self):
        stored = history(at(0), at(1), at(2))
        out = statistics_for(stored[:2], repository=None, total=len(stored))
        assert out.analysis_count == 3
        assert len(out.trend) == 2

    def test_it_falls_back_to_the_window_when_no_total_is_given(self):
        stored = history(at(0), at(1))
        assert statistics_for(stored, repository=None).analysis_count == 2

    def test_an_empty_scope_reports_zero_even_with_a_total(self):
        assert statistics_for((), repository=None, total=0).analysis_count == 0


def at(minute: int):
    """Return an outcome started ``minute`` minutes after the reference instant."""
    return make_outcome(started_at=START + timedelta(minutes=minute))
