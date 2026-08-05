"""What gates a merge, and what a reviewer reads when it does.

The conclusion tests are the ones that matter. A check that fails on a heuristic,
on a severity, or on a crash it mistook for a finding is a check a team turns
off - and every one of those is a single wrong line away.
"""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from tests.factories import make_finding, make_report
from tests.github import (
    CHECK_RUN_SNAPSHOT,
    golden_outcome,
    read_snapshot,
    removed_constant,
    renamed_parameter,
)
from veritas.adapters.github.checks import (
    CHECK_RUN_NAME,
    CheckConclusion,
    CheckRunRenderer,
    conclusion_for,
)
from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.cli.commands.analyze import _exit_code as cli_exit_code
from veritas.cli.exits import ExitCode
from veritas.cli.options import FailOn
from veritas.core.models import AnalysisReport, Finding, Severity, SourceLocation, Verdict


def outcome(*findings: Finding, diagnostics: Sequence[Diagnostic] = ()) -> AnalysisOutcome:
    return AnalysisOutcome(
        report=make_report(findings=findings), diagnostics=tuple(diagnostics)
    )


def _many() -> tuple[Finding, ...]:
    """Return enough findings, each long enough, to exceed the text budget."""
    return tuple(
        make_finding(message=f"finding {index} " + "x" * 2_000) for index in range(60)
    )


class TestTheConclusion:
    def test_a_proven_break_fails_the_check(self):
        report = make_report(findings=(renamed_parameter(),))
        assert conclusion_for(report) is CheckConclusion.FAILURE

    def test_nothing_proven_wrong_passes(self):
        assert conclusion_for(make_report()) is CheckConclusion.SUCCESS

    @pytest.mark.parametrize(
        "verdict", [Verdict.LIKELY_STALE, Verdict.UNVERIFIABLE, Verdict.VERIFIED_CONSISTENT]
    )
    def test_no_other_verdict_can_fail_a_check(self, verdict):
        """`LIKELY_STALE` never blocks, and an abstention is not a failure."""
        report = make_report(findings=(make_finding(verdict=verdict, evidence=()),))
        assert conclusion_for(report) is CheckConclusion.SUCCESS

    @pytest.mark.parametrize("severity", list(Severity))
    def test_severity_cannot_change_the_conclusion(self, severity):
        """Severity is policy; the verdict is fact. Fusing them lets policy hide one."""
        report = make_report(findings=(make_finding(severity=severity),))
        assert conclusion_for(report) is CheckConclusion.FAILURE

    def test_a_diagnostic_alone_does_not_fail_the_check(self):
        assert conclusion_for(make_report()) is CheckConclusion.SUCCESS

    def test_a_non_gating_run_reports_without_blocking(self):
        report = make_report(findings=(renamed_parameter(),))
        assert conclusion_for(report, gating=False) is CheckConclusion.NEUTRAL

    def test_it_agrees_with_the_exit_code_on_every_report(self):
        """Two surfaces, one policy, one input. They must not be able to drift."""
        for findings in ((), (renamed_parameter(),), (make_finding(verdict=Verdict.LIKELY_STALE),)):
            report = make_report(findings=findings)
            gated = conclusion_for(report) is CheckConclusion.FAILURE
            exits = _exit_code(report) is ExitCode.FINDINGS
            assert gated == exits


def _exit_code(report: AnalysisReport) -> ExitCode:
    """The CLI's policy, invoked so the two surfaces can be compared directly."""
    return cli_exit_code(broken=len(report.broken), fail_on=FailOn.BROKEN)


class TestTheCompletedRun:
    def test_it_reports_on_the_commit_under_review(self):
        request = CheckRunRenderer().completed(outcome(), "b" * 40)
        assert request.head_sha == "b" * 40
        assert request.name == CHECK_RUN_NAME

    def test_the_title_counts_what_was_proven_wrong(self):
        assert "No documentation" in CheckRunRenderer().completed(outcome(), "sha").title
        one = CheckRunRenderer().completed(outcome(renamed_parameter()), "sha")
        assert one.title == "1 documentation claim proven wrong"
        two = CheckRunRenderer().completed(outcome(renamed_parameter(), removed_constant()), "sha")
        assert two.title == "2 documentation claims proven wrong"

    def test_the_summary_carries_every_counter(self):
        summary = CheckRunRenderer().completed(golden_outcome(), "sha").summary
        for label in ("files scanned", "parse failures", "symbols indexed", "claims extracted"):
            assert label in summary

    def test_the_summary_carries_every_verdict_count(self):
        summary = CheckRunRenderer().completed(golden_outcome(), "sha").summary
        for label in ("verified broken", "likely stale", "unverifiable", "verified consistent"):
            assert label in summary

    def test_reduced_coverage_is_stated_rather_than_implied(self):
        gap = Diagnostic(
            code=DiagnosticCode.PARSE_FAILED,
            message="File contains a syntax error",
            location=SourceLocation.at("src/a.py", 1),
        )
        summary = CheckRunRenderer().completed(outcome(diagnostics=(gap,)), "sha").summary
        assert "Coverage was reduced: 1 diagnostic" in summary

    def test_a_clean_run_says_nothing_about_coverage(self):
        assert "Coverage was reduced" not in CheckRunRenderer().completed(outcome(), "sha").summary

    def test_findings_outside_the_diff_are_listed_in_full(self):
        elsewhere = removed_constant()
        text = CheckRunRenderer().completed(outcome(), "sha", uncommented=(elsewhere,)).text
        assert "Findings outside this diff" in text
        assert elsewhere.fingerprint in text
        assert "README.md:7" in text

    def test_nothing_outside_the_diff_means_no_such_section(self):
        assert "Findings outside this diff" not in CheckRunRenderer().completed(outcome(), "s").text

    def test_the_gaps_are_listed_with_where_they_are(self):
        text = CheckRunRenderer().completed(golden_outcome(), "sha").text
        assert "Coverage gaps" in text
        assert "src/mypkg/broken.py:4" in text

    def test_a_gap_with_no_location_names_its_subject(self):
        text = CheckRunRenderer().completed(golden_outcome(), "sha").text
        assert "base_revision_degraded" in text

    def test_a_long_body_says_it_was_truncated(self):
        text = CheckRunRenderer().completed(outcome(), "sha", uncommented=_many()).text
        assert "truncated" in text
        assert len(text) < 65_535

    def test_truncation_cannot_swallow_its_own_notice(self):
        """A cut inside a fingerprint marker leaves `<!--` open to the end."""
        text = CheckRunRenderer().completed(outcome(), "sha", uncommented=_many()).text
        assert text.count("<!--") == text.count("-->")

    def test_more_findings_than_are_listed_are_counted(self):
        many = tuple(make_finding(message=f"finding {index}") for index in range(60))
        text = CheckRunRenderer().completed(outcome(), "sha", uncommented=many).text
        assert "10 further findings were not listed" in text

    def test_more_diagnostics_than_are_listed_are_counted(self):
        gaps = tuple(
            Diagnostic(
                code=DiagnosticCode.PARSE_FAILED,
                message="unparseable",
                location=SourceLocation.at(f"src/f{index}.py", 1),
            )
            for index in range(25)
        )
        text = CheckRunRenderer().completed(outcome(diagnostics=gaps), "sha").text
        assert "5 further diagnostics were not listed" in text

    def test_a_non_gating_renderer_never_fails_a_check(self):
        request = CheckRunRenderer(gating=False).completed(outcome(renamed_parameter()), "sha")
        assert request.conclusion is CheckConclusion.NEUTRAL


class TestTheOtherStates:
    def test_a_started_run_has_no_conclusion(self):
        request = CheckRunRenderer().in_progress("b" * 40)
        assert request.conclusion is None
        assert request.head_sha == "b" * 40

    def test_a_failed_analysis_is_cancelled_rather_than_failed(self):
        """"I crashed" must never be reported as "your documentation is wrong"."""
        request = CheckRunRenderer().failed("sha", "git is not installed")
        assert request.conclusion is CheckConclusion.CANCELLED
        assert "git is not installed" in request.summary


class TestTheGoldenCheckRun:
    def test_the_rendering_is_what_it_was(self):
        request = CheckRunRenderer().completed(
            golden_outcome(), "b" * 40, uncommented=(removed_constant(),)
        )
        rendered = f"{request.title}\n\n{request.summary}\n\n{request.text}\n"
        assert rendered == read_snapshot(CHECK_RUN_SNAPSHOT)
