"""One claim, one answer - including when the answer is that there is none."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from tests.factories import make_claim, make_evidence, make_symbol
from tests.verification import verification_context
from veritas.analysis.verification import (
    DEFAULT_RULES,
    RuleRegistry,
    VerificationContext,
    VerificationEngine,
    VerificationResult,
)
from veritas.analysis.verification.findings import UNVERIFIABLE_RULE_ID
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.rules.base import VerificationRule
from veritas.core.models import AnalysisContext, Claim, ClaimKind, ClaimSet, SymbolTable, Verdict

BROKEN = Reason.of(ReasonCode.PARAMETER_ABSENT, symbol="f", target="timeout")
CONSISTENT = Reason.of(ReasonCode.SYMBOL_PRESENT, subject="a", symbol="b")


class Scripted(VerificationRule):
    """A rule that returns whatever the test told it to."""

    def __init__(
        self,
        outcome: Outcome,
        rule_id: str = "V900-stub",
        kinds: frozenset[ClaimKind] = frozenset({ClaimKind.SYMBOL_EXISTS}),
    ) -> None:
        self._outcome = outcome
        self._rule_id = rule_id
        self._kinds = kinds
        self.calls = 0

    @property
    def rule_id(self) -> str:
        return self._rule_id

    @property
    def description(self) -> str:
        return "scripted"

    @property
    def supported_kinds(self) -> frozenset[ClaimKind]:
        return self._kinds

    def evaluate(self, claim: Claim, context: VerificationContext) -> Outcome:
        del claim, context
        self.calls += 1
        return self._outcome


def run(*rules: VerificationRule, claims: Sequence[Claim]) -> VerificationResult:
    context = AnalysisContext(
        symbols=SymbolTable.build([make_symbol()]), claims=ClaimSet.build(claims)
    )
    return VerificationEngine(registry=RuleRegistry.of(*rules)).verify(context)


class TestEveryClaimIsAnswered:
    def test_a_decided_claim_yields_the_rule_s_finding(self):
        result = run(
            Scripted(Outcome.consistent(CONSISTENT)), claims=[make_claim()]
        )
        assert [finding.rule_id for finding in result] == ["V900-stub"]

    def test_a_declined_claim_yields_one_unverifiable_carrying_the_reason(self):
        reason = Reason.of(ReasonCode.UNRESOLVED_UNOWNED, subject="requests.get", root="requests")
        result = run(Scripted(Outcome.abstained(reason)), claims=[make_claim()])
        assert len(result) == 1
        assert result.findings[0].rule_id == UNVERIFIABLE_RULE_ID
        assert result.findings[0].message == reason.message

    def test_an_abstention_s_citations_survive_onto_the_finding(self):
        reason = Reason.of(ReasonCode.AMBIGUOUS_REFERENCE, subject="s", count=2, candidates="a, b")
        result = run(
            Scripted(Outcome.abstained(reason, evidence=(make_evidence(),))),
            claims=[make_claim()],
        )
        assert len(result.findings[0].evidence) == 1

    def test_a_claim_no_rule_supports_still_produces_a_record(self):
        result = run(claims=[make_claim(kind=ClaimKind.CLI_FLAG, asserted_value="--verbose")])
        assert result.findings[0].verdict is Verdict.UNVERIFIABLE
        assert "cli_flag" in result.findings[0].message

    def test_a_prose_claim_says_why_it_can_never_be_answered(self):
        result = run(claims=[make_claim(kind=ClaimKind.PROSE)])
        assert "describes behaviour" in result.findings[0].message


class TestOneAnswerPerClaim:
    def test_a_verdict_suppresses_every_abstention_on_the_same_claim(self):
        decided = Scripted(Outcome.broken(BROKEN, evidence=(make_evidence(),)), "V900-stub")
        declined = Scripted(
            Outcome.abstained(Reason.of(ReasonCode.NO_RULE, kind="x")), "V901-stub"
        )
        result = run(declined, decided, claims=[make_claim()])
        assert [finding.verdict for finding in result] == [Verdict.VERIFIED_BROKEN]

    def test_only_the_first_abstention_is_reported(self):
        first = Scripted(
            Outcome.abstained(Reason.of(ReasonCode.NO_RULE, kind="first")), "V900-stub"
        )
        second = Scripted(
            Outcome.abstained(Reason.of(ReasonCode.NO_RULE, kind="second")), "V901-stub"
        )
        result = run(first, second, claims=[make_claim()])
        assert len(result) == 1
        assert "first" in result.findings[0].message

    def test_two_rules_that_both_decide_both_report(self):
        first = Scripted(Outcome.consistent(CONSISTENT), "V900-stub")
        second = Scripted(Outcome.broken(BROKEN, evidence=(make_evidence(),)), "V901-stub")
        result = run(first, second, claims=[make_claim()])
        assert len(result) == 2


class TestOrdering:
    def test_findings_are_ordered_by_where_the_claim_is(self):
        claims = [
            make_claim(path="b.md", line=1, raw_text="second file"),
            make_claim(path="a.md", line=9, raw_text="later line"),
            make_claim(path="a.md", line=2, raw_text="earlier line"),
        ]
        result = run(Scripted(Outcome.consistent(CONSISTENT)), claims=claims)
        assert [str(finding.claim.location) for finding in result] == ["a.md:2", "a.md:9", "b.md:1"]

    def test_order_does_not_depend_on_the_order_claims_arrived_in(self):
        claims = [
            make_claim(path="a.md", line=2, raw_text="one"),
            make_claim(path="a.md", line=1, raw_text="two"),
        ]
        forwards = run(Scripted(Outcome.consistent(CONSISTENT)), claims=claims)
        backwards = run(Scripted(Outcome.consistent(CONSISTENT)), claims=list(reversed(claims)))
        assert [f.fingerprint for f in forwards] == [f.fingerprint for f in backwards]


class TestResult:
    def test_counters_cover_every_verdict_including_the_zeroes(self):
        result = run(Scripted(Outcome.consistent(CONSISTENT)), claims=[make_claim()])
        assert result.verdict_counts[Verdict.VERIFIED_CONSISTENT] == 1
        assert result.verdict_counts[Verdict.LIKELY_STALE] == 0
        assert set(result.verdict_counts) == set(Verdict)

    def test_findings_are_partitioned_by_verdict(self):
        broken = Scripted(Outcome.broken(BROKEN, evidence=(make_evidence(),)), "V900-stub")
        result = run(broken, claims=[make_claim()])
        assert len(result.broken) == 1
        assert result.consistent == ()
        assert result.unverifiable == ()

    def test_an_empty_result_is_legal(self):
        assert len(VerificationResult.build()) == 0
        assert list(VerificationResult.build()) == []


class TestPortCompliance:
    def test_verify_returns_a_finding_for_a_decided_claim(self):
        rule = Scripted(Outcome.consistent(CONSISTENT))
        context = verification_context([make_symbol()]).analysis
        assert rule.verify(make_claim(), context) is not None

    def test_verify_returns_none_when_the_rule_abstains(self):
        rule = Scripted(Outcome.abstained(Reason.of(ReasonCode.NO_RULE, kind="x")))
        context = verification_context([make_symbol()]).analysis
        assert rule.verify(make_claim(), context) is None

    def test_the_port_entry_point_is_declared_final(self):
        assert getattr(VerificationRule.verify, "__final__", False) is True

    @pytest.mark.parametrize("rule", DEFAULT_RULES, ids=lambda rule: rule.rule_id)
    def test_no_shipped_rule_routes_around_the_finding_builder(self, rule):
        assert type(rule).verify is VerificationRule.verify
