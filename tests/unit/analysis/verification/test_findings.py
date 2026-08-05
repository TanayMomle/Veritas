"""Severity is policy, and a rule never picks its own."""

from __future__ import annotations

import pytest

from tests.factories import make_change, make_claim, make_evidence
from veritas.analysis.verification.findings import (
    BROKEN_SEVERITY,
    UNVERIFIABLE_RULE_ID,
    FindingBuilder,
    severity_for,
)
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.core.models import RULE_ID_PATTERN, ClaimKind, Severity, Verdict
from veritas.shared.errors import DomainValidationError

BROKEN = Reason.of(ReasonCode.PARAMETER_ABSENT, symbol="f", target="timeout")
CONSISTENT = Reason.of(ReasonCode.PARAMETER_PRESENT, symbol="f", target="timeout")
ABSTAINED = Reason.of(ReasonCode.AMBIGUOUS_REFERENCE, subject="send", count=2, candidates="a, b")


class TestSeverityPolicy:
    @pytest.mark.parametrize("kind", list(ClaimKind), ids=lambda kind: kind.value)
    def test_every_claim_kind_has_a_broken_severity(self, kind):
        assert BROKEN_SEVERITY[kind] in set(Severity)

    def test_a_broken_example_outranks_a_broken_value(self):
        assert severity_for(Verdict.VERIFIED_BROKEN, ClaimKind.SIGNATURE) is Severity.HIGH
        assert severity_for(Verdict.VERIFIED_BROKEN, ClaimKind.DEFAULT_VALUE) is Severity.MEDIUM

    @pytest.mark.parametrize(
        "verdict", [Verdict.VERIFIED_CONSISTENT, Verdict.UNVERIFIABLE, Verdict.LIKELY_STALE]
    )
    def test_nothing_that_is_not_a_contradiction_asks_for_attention(self, verdict):
        assert severity_for(verdict, ClaimKind.SIGNATURE) is Severity.LOW


class TestBuild:
    def test_the_message_is_the_reason_and_nothing_else(self):
        finding = FindingBuilder().build(
            make_claim(kind=ClaimKind.PARAMETER_EXISTS, target="timeout"),
            Outcome.broken(BROKEN, evidence=(make_evidence(),), changes=(make_change(),)),
            rule_id="V002-parameter-missing",
        )
        assert finding.message == BROKEN.message
        assert finding.verdict is Verdict.VERIFIED_BROKEN
        assert finding.severity is Severity.HIGH
        assert len(finding.changes) == 1

    def test_an_agreement_becomes_a_low_finding(self):
        finding = FindingBuilder().build(
            make_claim(kind=ClaimKind.PARAMETER_EXISTS, target="timeout"),
            Outcome.consistent(CONSISTENT, evidence=(make_evidence(),)),
            rule_id="V002-parameter-missing",
        )
        assert finding.verdict is Verdict.VERIFIED_CONSISTENT
        assert finding.severity is Severity.LOW

    def test_an_abstention_is_not_a_finding_a_rule_may_report(self):
        with pytest.raises(DomainValidationError, match="not a finding"):
            FindingBuilder().build(
                make_claim(), Outcome.abstained(ABSTAINED), rule_id="V002-parameter-missing"
            )


class TestUnverifiable:
    def test_it_carries_the_reserved_rule_id(self):
        finding = FindingBuilder().unverifiable(make_claim(), ABSTAINED)
        assert finding.rule_id == UNVERIFIABLE_RULE_ID
        assert RULE_ID_PATTERN.match(UNVERIFIABLE_RULE_ID)
        assert finding.verdict is Verdict.UNVERIFIABLE
        assert finding.message == ABSTAINED.message

    def test_it_may_cite_what_was_ambiguous(self):
        finding = FindingBuilder().unverifiable(
            make_claim(), ABSTAINED, evidence=(make_evidence(),)
        )
        assert len(finding.evidence) == 1

    def test_a_reason_that_concludes_something_is_not_an_abstention(self):
        with pytest.raises(DomainValidationError, match="concludes nothing"):
            FindingBuilder().unverifiable(make_claim(), BROKEN)

    def test_prose_can_be_reported_as_unverifiable(self):
        finding = FindingBuilder().unverifiable(
            make_claim(kind=ClaimKind.PROSE),
            Reason.of(ReasonCode.NOT_DETERMINISTIC, kind="prose"),
        )
        assert finding.verdict is Verdict.UNVERIFIABLE
