"""V005 - a constant is compared as a value, and only when it is one."""

from __future__ import annotations

from tests.factories import make_change, make_claim, make_symbol
from tests.verification import verification_context
from veritas.analysis.verification.reasons import ReasonCode
from veritas.analysis.verification.rules import ConstantValueRule
from veritas.core.models import ChangeKind, Claim, ClaimKind, Symbol, SymbolKind, Verdict

RULE = ConstantValueRule()


def claim(value: str = "30", subject: str = "mypkg.client.TIMEOUT") -> Claim:
    return make_claim(kind=ClaimKind.CONSTANT_VALUE, subject=subject, asserted_value=value)


def constant(value: str | None, name: str = "mypkg.client.TIMEOUT") -> Symbol:
    return make_symbol(qualified_name=name, kind=SymbolKind.CONSTANT, value=value)


class TestAgreement:
    def test_an_equal_value_is_consistent(self):
        outcome = RULE.evaluate(claim(), verification_context([constant("30")]))
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT
        assert outcome.reason.code is ReasonCode.CONSTANT_AGREES

    def test_spelling_does_not_decide_a_verdict(self):
        outcome = RULE.evaluate(claim("30"), verification_context([constant("0x1E")]))
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT


class TestContradiction:
    def test_a_different_value_is_broken_without_any_diff(self):
        outcome = RULE.evaluate(claim("3"), verification_context([constant("5")]))
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.CONSTANT_MISMATCH
        assert outcome.changes == ()
        assert outcome.evidence[0].expected == "3"

    def test_a_recorded_change_becomes_the_explanation(self):
        context = verification_context(
            [constant("5")],
            changes=[
                make_change(
                    kind=ChangeKind.CONSTANT_VALUE_CHANGED,
                    qualified_name="mypkg.client.TIMEOUT",
                    before="3",
                    after="5",
                )
            ],
        )
        outcome = RULE.evaluate(claim("3"), context)
        assert outcome.changes[0].kind is ChangeKind.CONSTANT_VALUE_CHANGED
        assert len(outcome.evidence) == 2


class TestAbstention:
    def test_a_value_bound_to_a_name_is_not_compared(self):
        outcome = RULE.evaluate(claim("100"), verification_context([constant("DEFAULT_LIMIT")]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.VALUE_NOT_COMPARABLE

    def test_a_bare_annotation_binds_no_value_to_contradict(self):
        outcome = RULE.evaluate(claim(), verification_context([constant(None)]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.NO_DECLARED_VALUE

    def test_a_subject_that_is_not_a_constant_is_a_different_question(self):
        method = make_symbol(qualified_name="mypkg.client.TIMEOUT", kind=SymbolKind.FUNCTION)
        outcome = RULE.evaluate(claim(), verification_context([method]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.NOT_A_CONSTANT
        assert "function" in outcome.reason.message

    def test_an_unowned_subject_never_reaches_the_comparison(self):
        outcome = RULE.evaluate(claim(subject="requests.TIMEOUT"), verification_context([]))
        assert outcome.reason.code is ReasonCode.UNRESOLVED_UNOWNED
