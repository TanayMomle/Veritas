"""Findings carry the guarantees that make Veritas safe to leave switched on."""

from __future__ import annotations

import pytest

from tests.factories import make_claim, make_evidence, make_finding
from veritas.core.models import (
    ClaimKind,
    Evidence,
    Finding,
    Severity,
    SourceLocation,
    SuggestedFix,
    Verdict,
)
from veritas.shared.errors import DomainValidationError


class TestEvidence:
    def test_requires_a_summary(self):
        with pytest.raises(DomainValidationError):
            Evidence(summary="  ", location=SourceLocation.at("src/client.py", 1))

    def test_describe_contrasts_documented_and_actual(self):
        evidence = make_evidence(summary="default changed", expected="30", actual="60")
        assert evidence.describe() == "default changed (documented: 30; actual: 60)"

    def test_describe_falls_back_to_the_summary(self):
        assert make_evidence(summary="symbol removed").describe() == "symbol removed"


class TestSuggestedFix:
    def test_must_actually_change_the_text(self):
        with pytest.raises(DomainValidationError):
            SuggestedFix(
                location=SourceLocation.at("README.md", 1),
                original="timeout=30",
                replacement="timeout=30",
                rationale="unchanged",
            )

    def test_must_explain_itself(self):
        with pytest.raises(DomainValidationError):
            SuggestedFix(
                location=SourceLocation.at("README.md", 1),
                original="timeout=30",
                replacement="timeout_s=60",
                rationale="",
            )


class TestFindingInvariants:
    def test_a_verified_break_must_cite_the_code(self):
        with pytest.raises(DomainValidationError):
            make_finding(verdict=Verdict.VERIFIED_BROKEN, evidence=())

    def test_prose_can_never_be_reported_as_verified_broken(self):
        # The architectural boundary, enforced by the type rather than by review.
        with pytest.raises(DomainValidationError):
            make_finding(claim=make_claim(kind=ClaimKind.PROSE), verdict=Verdict.VERIFIED_BROKEN)

    def test_prose_may_be_reported_as_likely_stale(self):
        finding = make_finding(
            claim=make_claim(kind=ClaimKind.PROSE),
            verdict=Verdict.LIKELY_STALE,
            severity=Severity.LOW,
            evidence=(),
        )
        assert finding.verdict is Verdict.LIKELY_STALE

    def test_consistent_documentation_has_nothing_to_fix(self):
        base = make_finding(verdict=Verdict.VERIFIED_CONSISTENT, evidence=())
        with pytest.raises(DomainValidationError):
            Finding(
                claim=base.claim,
                verdict=Verdict.VERIFIED_CONSISTENT,
                severity=Severity.LOW,
                rule_id=base.rule_id,
                message=base.message,
                suggested_fix=SuggestedFix(
                    location=SourceLocation.at("README.md", 1),
                    original="a",
                    replacement="b",
                    rationale="because",
                ),
            )

    @pytest.mark.parametrize("rule_id", ["signature", "v001-slug", "V1-slug", "V001-Slug", "V001-"])
    def test_rejects_malformed_rule_ids(self, rule_id):
        with pytest.raises(DomainValidationError):
            make_finding(rule_id=rule_id)

    def test_accepts_a_well_formed_rule_id(self):
        rule_id = "V042-default-value-drift"
        assert make_finding(rule_id=rule_id).rule_id == rule_id

    def test_requires_a_message(self):
        with pytest.raises(DomainValidationError):
            make_finding(message="   ")


class TestFindingIdentity:
    def test_fingerprint_is_stable_across_runs(self):
        assert make_finding().fingerprint == make_finding().fingerprint

    def test_fingerprint_survives_line_drift(self):
        # The property that stops a bot from re-commenting on every push.
        first = make_finding(claim=make_claim(line=10))
        second = make_finding(claim=make_claim(line=400))
        assert first.fingerprint == second.fingerprint

    def test_fingerprint_separates_different_rules(self):
        assert (
            make_finding(rule_id="V001-signature-mismatch").fingerprint
            != make_finding(rule_id="V002-removed-symbol").fingerprint
        )

    def test_fingerprint_separates_different_files(self):
        assert (
            make_finding(claim=make_claim(path="README.md")).fingerprint
            != make_finding(claim=make_claim(path="docs/api.md")).fingerprint
        )

    def test_fingerprint_cannot_be_supplied_by_a_caller(self):
        with pytest.raises(TypeError):
            Finding(  # type: ignore[call-arg]
                claim=make_claim(),
                verdict=Verdict.LIKELY_STALE,
                severity=Severity.LOW,
                rule_id="V001-x",
                message="m",
                fingerprint="forged",
            )


class TestFindingPresentation:
    def test_actionable_verdicts(self):
        assert make_finding(verdict=Verdict.VERIFIED_BROKEN).is_actionable
        assert make_finding(verdict=Verdict.LIKELY_STALE, evidence=()).is_actionable
        assert not make_finding(verdict=Verdict.VERIFIED_CONSISTENT, evidence=()).is_actionable
        assert not make_finding(verdict=Verdict.UNVERIFIABLE, evidence=()).is_actionable

    def test_severity_ranks_are_ordered(self):
        ranks = [severity.rank for severity in Severity]
        assert ranks == sorted(ranks)
        assert Severity.CRITICAL.rank < Severity.LOW.rank

    def test_sort_key_puts_severe_and_certain_findings_first(self):
        broken = make_finding(verdict=Verdict.VERIFIED_BROKEN, severity=Severity.CRITICAL)
        stale = make_finding(verdict=Verdict.LIKELY_STALE, severity=Severity.CRITICAL, evidence=())
        low = make_finding(verdict=Verdict.VERIFIED_BROKEN, severity=Severity.LOW)
        ordered = sorted([low, stale, broken], key=lambda finding: finding.sort_key)
        assert ordered == [broken, stale, low]

    def test_summarize_reads_as_a_citation(self):
        finding = make_finding(
            claim=make_claim(path="README.md", line=42),
            evidence=(make_evidence(summary="renamed", expected="timeout", actual="timeout_s"),),
        )
        summary = finding.summarize()
        assert summary.startswith("README.md:42 V001-signature-mismatch")
        assert "documented: timeout; actual: timeout_s" in summary
