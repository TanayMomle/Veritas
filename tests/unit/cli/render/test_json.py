"""What a machine is given.

The property that matters is not the shape but the absence of a policy: the JSON
renderer filters nothing and computes nothing. A consumer that wanted only the
breaks can select them; one that was never sent the abstentions cannot invent
them, and would read "no findings" as a clean bill of health.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tests.cli import REPORT_JSON_SNAPSHOT, analyse, read_snapshot
from tests.factories import (
    make_claim,
    make_evidence,
    make_parameter,
    make_report,
    make_signature,
)
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.cli.options import AnalyzeOptions, OutputFormat, Verbosity
from veritas.cli.render import renderer_for
from veritas.cli.render.json_report import JsonRenderer, outcome_json
from veritas.core.models import (
    REPORT_SCHEMA_VERSION,
    ChangeKind,
    ClaimKind,
    Finding,
    SemanticChange,
    Severity,
    SourceLocation,
    SuggestedFix,
    Verdict,
)


def document() -> dict[str, Any]:
    parsed: dict[str, Any] = json.loads(JsonRenderer().render(analyse()))
    return parsed


class TestSnapshot:
    def test_it_matches_the_recorded_document(self):
        assert JsonRenderer().render(analyse()) == read_snapshot(REPORT_JSON_SNAPSHOT)

    def test_the_recorded_document_parses(self):
        assert json.loads(read_snapshot(REPORT_JSON_SNAPSHOT))["findings"]


class TestShape:
    def test_it_declares_the_schema_the_report_carries(self):
        assert document()["schema_version"] == REPORT_SCHEMA_VERSION

    def test_it_names_what_was_analysed(self):
        target = document()["target"]
        assert target["repository"] == "repo"
        assert target["head_revision"] == "WORKTREE"
        assert target["base_revision"] is None
        assert target["is_incremental"] is False

    def test_every_counter_is_present(self):
        assert set(document()["stats"]) == {
            "files_scanned",
            "files_skipped",
            "parse_failures",
            "symbols_indexed",
            "documents_scanned",
            "claims_extracted",
        }

    def test_counts_are_given_per_verdict_and_per_severity(self):
        counts = document()["counts"]
        assert counts["by_verdict"]["verified_broken"] == 4
        assert counts["by_severity"]["high"] == 2

    def test_the_run_reports_when_it_happened(self):
        rendered = document()
        assert rendered["started_at"].startswith("2026-08-05T09:00:00")
        assert rendered["duration_seconds"] == 0.0


class TestFindings:
    def test_a_finding_carries_its_claim_evidence_and_identity(self):
        finding = next(
            item for item in document()["findings"] if item["rule_id"] == "V002-parameter-missing"
        )
        assert finding["verdict"] == "verified_broken"
        assert finding["severity"] == "high"
        assert finding["is_actionable"] is True
        assert finding["fingerprint"]
        assert finding["claim"]["target"] == "timeout"
        assert finding["claim"]["location"] == {
            "path": "docs/guide.md",
            "start_line": 12,
            "end_line": 12,
        }
        assert finding["evidence"][0]["actual"] == "self, url, timeout_s"

    def test_a_full_scan_carries_no_changes_and_no_fix(self):
        finding = document()["findings"][0]
        assert finding["changes"] == []
        assert finding["suggested_fix"] is None

    def test_nothing_is_filtered_out(self):
        rendered = document()
        verdicts = {finding["verdict"] for finding in rendered["findings"]}
        assert "unverifiable" in verdicts
        assert "verified_consistent" in verdicts
        assert len(rendered["findings"]) == sum(rendered["counts"]["by_verdict"].values())

    def test_the_diagnostics_travel_with_the_findings(self):
        diagnostic = document()["diagnostics"][0]
        assert diagnostic["code"] == "parse_failed"
        assert diagnostic["location"]["path"] == "src/demo/broken.py"
        assert diagnostic["subject"] == "src/demo/broken.py"


class TestTheFieldsAFullScanNeverProduces:
    """A suggested fix and a documented signature exist in the models today.

    Neither can appear in a CLI run - remediation is phase 7 and no extractor
    reaches this renderer with a signature claim in the fixture - so they are
    serialised here against hand-built objects rather than left to be discovered
    broken by the first consumer that has one.
    """

    def test_a_suggested_fix_is_serialised(self):
        finding = Finding(
            claim=make_claim(),
            verdict=Verdict.LIKELY_STALE,
            severity=Severity.LOW,
            rule_id="V001-signature-mismatch",
            message="The code this describes changed.",
            suggested_fix=SuggestedFix(
                location=SourceLocation.at("README.md", 42),
                original="timeout=30",
                replacement="timeout_s=60",
                rationale="The parameter was renamed.",
            ),
        )
        rendered = outcome_json(AnalysisOutcome(report=make_report(findings=(finding,))))
        fix = rendered["findings"][0]["suggested_fix"]
        assert fix["original"] == "timeout=30"
        assert fix["replacement"] == "timeout_s=60"
        assert fix["location"]["start_line"] == 42

    def test_a_change_is_serialised_whole(self):
        change = SemanticChange(
            kind=ChangeKind.PARAMETER_RENAMED,
            qualified_name="mypkg.client.Client.fetch",
            location=SourceLocation.at("src/mypkg/client.py", 88),
            target="timeout",
            before="timeout",
            after="timeout_s",
        )
        finding = Finding(
            claim=make_claim(kind=ClaimKind.PARAMETER_EXISTS, target="timeout"),
            verdict=Verdict.VERIFIED_BROKEN,
            severity=Severity.HIGH,
            rule_id="V002-parameter-missing",
            message="The parameter was renamed.",
            evidence=(make_evidence(),),
            changes=(change,),
        )
        rendered = outcome_json(AnalysisOutcome(report=make_report(findings=(finding,))))
        serialised = rendered["findings"][0]["changes"][0]
        assert serialised["kind"] == "parameter_renamed"
        assert serialised["before"] == "timeout"
        assert serialised["after"] == "timeout_s"
        assert serialised["is_breaking"] is True
        assert serialised["location"]["start_line"] == 88

    def test_a_documented_signature_is_serialised_parameter_by_parameter(self):
        claim = make_claim(
            kind=ClaimKind.SIGNATURE,
            asserted_signature=make_signature(
                make_parameter(name="url"),
                make_parameter(name="timeout", position=1, default="30"),
                returns="bytes",
            ),
        )
        finding = Finding(
            claim=claim,
            verdict=Verdict.VERIFIED_CONSISTENT,
            severity=Severity.LOW,
            rule_id="V001-signature-mismatch",
            message="The documented call still matches.",
        )
        rendered = outcome_json(AnalysisOutcome(report=make_report(findings=(finding,))))
        signature = rendered["findings"][0]["claim"]["asserted_signature"]
        assert [item["name"] for item in signature["parameters"]] == ["url", "timeout"]
        assert signature["parameters"][1]["default"] == "30"
        assert signature["return_annotation"] == "bytes"
        assert signature["is_async"] is False


class TestSelection:
    def test_the_format_chooses_this_renderer(self):
        options = AnalyzeOptions(path=Path(), output_format=OutputFormat.JSON)
        assert isinstance(renderer_for(options), JsonRenderer)

    def test_verbosity_does_not_reach_it(self):
        quiet = AnalyzeOptions(
            path=Path(), output_format=OutputFormat.JSON, verbosity=Verbosity.QUIET
        )
        verbose = AnalyzeOptions(
            path=Path(), output_format=OutputFormat.JSON, verbosity=Verbosity.VERBOSE
        )
        outcome = analyse()
        assert renderer_for(quiet).render(outcome) == renderer_for(verbose).render(outcome)
