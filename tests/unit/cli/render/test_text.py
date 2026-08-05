"""What a human is shown, pinned.

The snapshot is the net: it fails when a count moves, when a citation moves, when
a section is reordered, and when the engine underneath changes what it found.
Regenerating it is a separate, deliberate act::

    .venv/Scripts/python -m tests.regenerate_golden

Beside it are the properties a snapshot cannot express - that a renderer changes
nothing, and that the block ``README.md`` promises is the block that is rendered.
"""

from __future__ import annotations

from pathlib import Path

from tests.cli import REPORT_TEXT_SNAPSHOT, analyse, read_snapshot
from tests.factories import make_claim, make_evidence, make_report
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.cli.options import AnalyzeOptions, Verbosity
from veritas.cli.render import renderer_for
from veritas.cli.render.text import TextRenderer
from veritas.core.models import (
    ChangeKind,
    ClaimKind,
    Finding,
    SemanticChange,
    Severity,
    SourceLocation,
    Verdict,
)


def render(verbosity: Verbosity = Verbosity.NORMAL) -> str:
    """Return the fixture repository rendered at ``verbosity``."""
    options = AnalyzeOptions(path=Path(), verbosity=verbosity)
    return renderer_for(options).render(analyse())


def report_with(*findings: Finding):
    """Return a report over ``findings`` and nothing else."""
    return make_report(findings=findings)


class TestSnapshot:
    def test_the_verbose_report_matches_the_recorded_one(self):
        assert render(Verbosity.VERBOSE) == read_snapshot(REPORT_TEXT_SNAPSHOT)

    def test_the_snapshot_is_not_vacuous(self):
        recorded = read_snapshot(REPORT_TEXT_SNAPSHOT)
        assert "V002-parameter-missing" in recorded
        assert "V000-unverifiable" in recorded
        assert "Diagnostics (1)" in recorded


class TestTheHeadlineBlock:
    """The shape ``README.md`` advertises, rendered from a finding that has one.

    A full scan attaches no ``SemanticChange`` to anything, so the ``because:``
    line is unreachable from the CLI today. It is reachable from the engine, and
    it is what an incremental run will print, so it is pinned here rather than
    left to a phase that will assume it already worked.
    """

    def build(self) -> Finding:
        return Finding(
            claim=make_claim(
                kind=ClaimKind.PARAMETER_EXISTS,
                target="timeout",
                path="README.md",
                line=42,
                raw_text="client.fetch(url, timeout=30)",
            ),
            verdict=Verdict.VERIFIED_BROKEN,
            severity=Severity.HIGH,
            rule_id="V001-signature-mismatch",
            message="Parameter timeout of mypkg.client.Client.fetch was renamed to timeout_s.",
            evidence=(
                make_evidence(
                    summary="declared as fetch(self, url, timeout_s=60)",
                    expected="client.fetch(url, timeout=30)",
                    actual="client.fetch(url, timeout_s=60)",
                    line=88,
                ),
            ),
            changes=(
                SemanticChange(
                    kind=ChangeKind.PARAMETER_RENAMED,
                    qualified_name="mypkg.client.Client.fetch",
                    location=SourceLocation.at("src/mypkg/client.py", 88),
                    target="timeout",
                    before="timeout",
                    after="timeout_s",
                ),
            ),
        )

    def test_it_renders_location_rule_message_evidence_and_cause(self):
        rendered = TextRenderer(verbosity=Verbosity.QUIET).render(
            AnalysisOutcome(report=report_with(self.build()))
        )
        assert rendered.splitlines() == [
            "README.md:42  V001-signature-mismatch  "
            "Parameter timeout of mypkg.client.Client.fetch was renamed to timeout_s.",
            "  documented: client.fetch(url, timeout=30)",
            "  actual:     client.fetch(url, timeout_s=60)  src/mypkg/client.py:88",
            "  because:    parameter_renamed: mypkg.client.Client.fetch.timeout "
            "(timeout -> timeout_s)",
        ]

    def test_a_one_sided_change_still_reads(self):
        change = SemanticChange(
            kind=ChangeKind.SYMBOL_REMOVED,
            qualified_name="mypkg.client.drain",
            location=SourceLocation.at("src/mypkg/client.py", 90),
            before="drain",
        )
        finding = Finding(
            claim=make_claim(kind=ClaimKind.SYMBOL_EXISTS, subject="mypkg.client.drain"),
            verdict=Verdict.VERIFIED_BROKEN,
            severity=Severity.HIGH,
            rule_id="V006-symbol-missing",
            message="mypkg.client.drain no longer exists.",
            evidence=(make_evidence(summary="removed in this change"),),
            changes=(change,),
        )
        rendered = TextRenderer(verbosity=Verbosity.QUIET).render(
            AnalysisOutcome(report=report_with(finding))
        )
        assert "  because:    symbol_removed: mypkg.client.drain (drain ->)" in rendered

    def test_an_addition_reads_the_other_way(self):
        finding = Finding(
            claim=make_claim(kind=ClaimKind.SYMBOL_EXISTS, subject="mypkg.client.drain"),
            verdict=Verdict.VERIFIED_BROKEN,
            severity=Severity.HIGH,
            rule_id="V006-symbol-missing",
            message="mypkg.client.drain moved.",
            evidence=(make_evidence(summary="renamed in this change"),),
            changes=(
                SemanticChange(
                    kind=ChangeKind.SYMBOL_ADDED,
                    qualified_name="mypkg.client.flush",
                    location=SourceLocation.at("src/mypkg/client.py", 90),
                    after="flush",
                ),
            ),
        )
        rendered = TextRenderer(verbosity=Verbosity.QUIET).render(
            AnalysisOutcome(report=report_with(finding))
        )
        assert "  because:    symbol_added: mypkg.client.flush (-> flush)" in rendered

    def test_a_change_with_neither_side_is_named_without_a_transition(self):
        finding = Finding(
            claim=make_claim(kind=ClaimKind.SYMBOL_EXISTS, subject="mypkg.client.drain"),
            verdict=Verdict.VERIFIED_BROKEN,
            severity=Severity.HIGH,
            rule_id="V006-symbol-missing",
            message="The implementation moved.",
            evidence=(make_evidence(summary="body changed"),),
            changes=(
                SemanticChange(
                    kind=ChangeKind.BODY_CHANGED,
                    qualified_name="mypkg.client.drain",
                    location=SourceLocation.at("src/mypkg/client.py", 90),
                ),
            ),
        )
        rendered = TextRenderer(verbosity=Verbosity.QUIET).render(
            AnalysisOutcome(report=report_with(finding))
        )
        assert "  because:    body_changed: mypkg.client.drain\n" in rendered


class TestVolumes:
    def test_quiet_prints_findings_and_nothing_else(self):
        rendered = render(Verbosity.QUIET)
        assert "Repository" not in rendered
        assert "V002-parameter-missing" in rendered

    def test_normal_withholds_the_abstentions_and_says_how_many(self):
        rendered = render(Verbosity.NORMAL)
        assert "V000-unverifiable" not in rendered
        assert "8 further findings were not shown; use --verbose" in rendered

    def test_verbose_withholds_nothing(self):
        rendered = render(Verbosity.VERBOSE)
        assert "V000-unverifiable" in rendered
        assert "further findings were not shown" not in rendered

    def test_a_quiet_clean_run_renders_nothing(self):
        outcome = AnalysisOutcome(report=report_with())
        assert TextRenderer(verbosity=Verbosity.QUIET).render(outcome) == ""


class TestPurity:
    def test_rendering_changes_nothing_it_was_given(self):
        outcome = analyse()
        before = (outcome.report, outcome.diagnostics)
        TextRenderer(verbosity=Verbosity.VERBOSE).render(outcome)
        assert (outcome.report, outcome.diagnostics) == before

    def test_the_report_is_newline_terminated(self):
        assert render(Verbosity.NORMAL).endswith("\n")
