"""V003 - defaults are compared as values, and only when both are values."""

from __future__ import annotations

from tests.factories import make_change, make_claim, make_parameter, make_signature, make_symbol
from tests.verification import verification_context
from veritas.analysis.verification.reasons import ReasonCode
from veritas.analysis.verification.rules import DefaultValueRule
from veritas.core.models import (
    ChangeKind,
    Claim,
    ClaimKind,
    Parameter,
    ParameterKind,
    Symbol,
    SymbolKind,
    Verdict,
)

RULE = DefaultValueRule()


def claim(value: str = "30", target: str = "timeout") -> Claim:
    return make_claim(
        kind=ClaimKind.DEFAULT_VALUE,
        subject="mypkg.client.Client.fetch",
        target=target,
        asserted_value=value,
    )


def method(*parameters: Parameter) -> Symbol:
    return make_symbol(
        qualified_name="mypkg.client.Client.fetch",
        kind=SymbolKind.METHOD,
        signature=make_signature(*parameters),
    )


def parameter(
    default: str | None,
    name: str = "timeout",
    kind: ParameterKind = ParameterKind.POSITIONAL_OR_KEYWORD,
) -> Parameter:
    return make_parameter(name=name, kind=kind, position=0, default=default)


class TestAgreement:
    def test_an_equal_default_is_consistent(self):
        outcome = RULE.evaluate(claim(), verification_context([method(parameter("30"))]))
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT
        assert outcome.reason.code is ReasonCode.DEFAULT_AGREES

    def test_spelling_does_not_decide_a_verdict(self):
        outcome = RULE.evaluate(
            claim("'utf-8'"), verification_context([method(parameter('"utf-8"'))])
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT

    def test_a_documented_none_matches_a_declared_none(self):
        outcome = RULE.evaluate(claim("None"), verification_context([method(parameter("None"))]))
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT


class TestContradiction:
    def test_a_different_literal_is_broken_without_any_diff(self):
        outcome = RULE.evaluate(claim("30"), verification_context([method(parameter("60"))]))
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.DEFAULT_MISMATCH
        assert outcome.changes == ()
        assert outcome.evidence[0].expected == "30"
        assert outcome.evidence[0].actual == "60"

    def test_a_recorded_change_becomes_the_explanation(self):
        context = verification_context(
            [method(parameter("60"))],
            changes=[
                make_change(
                    kind=ChangeKind.DEFAULT_CHANGED, target="timeout", before="30", after="60"
                )
            ],
        )
        outcome = RULE.evaluate(claim(), context)
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.changes[0].kind is ChangeKind.DEFAULT_CHANGED
        assert len(outcome.evidence) == 2

    def test_a_required_parameter_documented_as_defaulted_is_broken(self):
        outcome = RULE.evaluate(claim(), verification_context([method(parameter(None))]))
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.DEFAULT_ABSENT


class TestAbstention:
    def test_a_declared_name_is_not_compared_with_a_documented_literal(self):
        outcome = RULE.evaluate(
            claim("30"), verification_context([method(parameter("DEFAULT_TIMEOUT"))])
        )
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.VALUE_NOT_COMPARABLE

    def test_a_variadic_parameter_cannot_carry_a_default(self):
        outcome = RULE.evaluate(
            claim("()", target="items"),
            verification_context(
                [method(parameter(None, name="items", kind=ParameterKind.VAR_POSITIONAL))]
            ),
        )
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.DEFAULT_NOT_APPLICABLE

    def test_an_absent_parameter_is_deferred_to_the_claim_that_owns_it(self):
        outcome = RULE.evaluate(
            claim(), verification_context([method(parameter("30", name="timeout_s"))])
        )
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.PARAMETER_ABSENT_DEFERRED

    def test_var_keyword_is_reported_before_the_deferral(self):
        outcome = RULE.evaluate(
            claim(),
            verification_context(
                [method(parameter(None, name="options", kind=ParameterKind.VAR_KEYWORD))]
            ),
        )
        assert outcome.reason.code is ReasonCode.ABSORBED_BY_VAR_KEYWORD

    def test_a_subject_with_no_signature_abstains(self):
        cls = make_symbol(qualified_name="mypkg.client.Client", kind=SymbolKind.CLASS)
        outcome = RULE.evaluate(
            make_claim(
                kind=ClaimKind.DEFAULT_VALUE,
                subject="mypkg.client.Client",
                target="retries",
                asserted_value="3",
            ),
            verification_context([cls]),
        )
        assert outcome.reason.code is ReasonCode.NOT_CALLABLE
