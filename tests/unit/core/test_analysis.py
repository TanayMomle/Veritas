"""Analysis context and report: the engine's input and output boundary."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tests.factories import make_claim, make_finding, make_report, make_symbol
from veritas.core.models import (
    REPORT_SCHEMA_VERSION,
    AnalysisContext,
    AnalysisReport,
    AnalysisStats,
    AnalysisTarget,
    ChangeKind,
    ChangeSet,
    ClaimSet,
    SemanticChange,
    Severity,
    SymbolTable,
    Verdict,
)
from veritas.shared.errors import DomainValidationError

STARTED = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


class TestAnalysisTarget:
    def test_requires_a_repository(self):
        with pytest.raises(DomainValidationError):
            AnalysisTarget(repository="  ")

    def test_incremental_when_a_base_revision_is_present(self):
        assert AnalysisTarget("acme/widgets", "head", "base").is_incremental
        assert not AnalysisTarget("acme/widgets", "head").is_incremental

    @pytest.mark.parametrize(
        ("target", "expected"),
        [
            (AnalysisTarget("acme/widgets", "head", "base"), "acme/widgets@base..head"),
            (AnalysisTarget("acme/widgets", "head"), "acme/widgets@head"),
            (AnalysisTarget("acme/widgets"), "acme/widgets"),
        ],
    )
    def test_str_describes_the_comparison(self, target, expected):
        assert str(target) == expected


class TestAnalysisStats:
    def test_rejects_negative_counters(self):
        with pytest.raises(DomainValidationError):
            AnalysisStats(parse_failures=-1)

    def test_defaults_are_zero(self):
        assert AnalysisStats().symbols_indexed == 0


class TestAnalysisContext:
    def test_minimal_context_needs_only_a_symbol_table(self):
        context = AnalysisContext(symbols=SymbolTable.build([make_symbol()]))
        assert not context.is_incremental
        assert context.changes_for("mypkg.client.Client.fetch") == ()
        assert len(context.claims) == 0

    def test_incremental_context_exposes_changes_for_a_symbol(self):
        changes = ChangeSet.build(
            [SemanticChange(kind=ChangeKind.BODY_CHANGED, qualified_name="mypkg.fetch")]
        )
        context = AnalysisContext(
            symbols=SymbolTable.build([make_symbol("mypkg.fetch")]),
            claims=ClaimSet.build([make_claim(subject="mypkg.fetch")]),
            changes=changes,
            base_symbols=SymbolTable.build([]),
        )
        assert context.is_incremental
        assert len(context.changes_for("mypkg.fetch")) == 1


class TestAnalysisReport:
    def test_requires_timezone_aware_timestamps(self):
        with pytest.raises(DomainValidationError):
            AnalysisReport(
                target=AnalysisTarget("acme/widgets"),
                started_at=datetime(2026, 1, 1, 12, 0, 0),  # noqa: DTZ001 - the case under test
                finished_at=STARTED,
            )

    def test_rejects_a_report_that_finished_before_it_started(self):
        with pytest.raises(DomainValidationError):
            AnalysisReport(
                target=AnalysisTarget("acme/widgets"),
                started_at=STARTED,
                finished_at=STARTED - timedelta(seconds=1),
            )

    def test_duration_is_derived(self):
        assert make_report().duration_seconds == 5.0

    def test_records_the_schema_version(self):
        assert make_report().schema_version == REPORT_SCHEMA_VERSION

    def test_build_deduplicates_by_fingerprint(self):
        # The same rule firing twice on the same claim is one problem, not two.
        duplicate = make_finding()
        report = make_report(findings=(duplicate, make_finding()))
        assert len(report) == 1

    def test_build_orders_findings_for_presentation(self):
        low = make_finding(claim=make_claim(path="a.md"), severity=Severity.LOW, rule_id="V002-low")
        critical = make_finding(
            claim=make_claim(path="b.md"), severity=Severity.CRITICAL, rule_id="V001-critical"
        )
        report = make_report(findings=(low, critical))
        assert [finding.severity for finding in report] == [Severity.CRITICAL, Severity.LOW]

    def test_partitions_by_verdict_and_severity(self):
        report = make_report(
            findings=(
                make_finding(verdict=Verdict.VERIFIED_BROKEN, rule_id="V001-a"),
                make_finding(verdict=Verdict.LIKELY_STALE, rule_id="V002-b", evidence=()),
            )
        )
        assert len(report.broken) == 1
        assert len(report.actionable) == 2
        assert report.verdict_counts[Verdict.VERIFIED_BROKEN] == 1
        assert report.verdict_counts[Verdict.UNVERIFIABLE] == 0
        assert report.severity_counts[Severity.HIGH] == 2

    def test_counts_include_every_enum_member(self):
        report = make_report()
        assert set(report.verdict_counts) == set(Verdict)
        assert set(report.severity_counts) == set(Severity)

    def test_with_findings_preserves_everything_else(self):
        original = make_report(stats=AnalysisStats(symbols_indexed=17))
        replaced = original.with_findings((make_finding(),))
        assert replaced.stats.symbols_indexed == 17
        assert replaced.target == original.target
        assert replaced.duration_seconds == original.duration_seconds
        assert len(replaced) == 1
