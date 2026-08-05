"""V004 - a return type is compared only where a declaration states one."""

from __future__ import annotations

from tests.factories import make_change, make_claim, make_parameter, make_signature, make_symbol
from tests.verification import verification_context
from veritas.analysis.verification.reasons import ReasonCode
from veritas.analysis.verification.rules import ReturnTypeRule
from veritas.core.models import ChangeKind, Claim, ClaimKind, Symbol, SymbolKind, Verdict

RULE = ReturnTypeRule()


def claim(value: str = "bytes") -> Claim:
    return make_claim(
        kind=ClaimKind.RETURN_TYPE, subject="mypkg.client.Client.fetch", asserted_value=value
    )


def method(returns: str | None) -> Symbol:
    return make_symbol(
        qualified_name="mypkg.client.Client.fetch",
        kind=SymbolKind.METHOD,
        signature=make_signature(make_parameter(name="self"), returns=returns),
    )


class TestAgreement:
    def test_a_matching_annotation_is_consistent(self):
        outcome = RULE.evaluate(claim(), verification_context([method("bytes")]))
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT
        assert outcome.reason.code is ReasonCode.RETURN_TYPE_AGREES

    def test_a_documented_none_matches_a_declared_none(self):
        outcome = RULE.evaluate(claim("None"), verification_context([method("None")]))
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT


class TestContradiction:
    def test_a_different_simple_type_is_broken_without_any_diff(self):
        outcome = RULE.evaluate(claim("str"), verification_context([method("bytes")]))
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.RETURN_TYPE_MISMATCH
        assert outcome.changes == ()

    def test_a_recorded_change_becomes_the_explanation(self):
        context = verification_context(
            [method("bytes")],
            changes=[
                make_change(kind=ChangeKind.RETURN_TYPE_CHANGED, before="str", after="bytes")
            ],
        )
        outcome = RULE.evaluate(claim("str"), context)
        assert outcome.changes[0].kind is ChangeKind.RETURN_TYPE_CHANGED
        assert len(outcome.evidence) == 2


class TestAbstention:
    def test_an_unannotated_declaration_contradicts_nothing(self):
        outcome = RULE.evaluate(claim(), verification_context([method(None)]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.NO_RETURN_ANNOTATION

    def test_a_subscripted_type_is_a_modelling_choice_not_a_contradiction(self):
        outcome = RULE.evaluate(claim("list[str]"), verification_context([method("Sequence")]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.TYPE_NOT_COMPARABLE

    def test_a_union_is_not_compared(self):
        outcome = RULE.evaluate(claim("bytes"), verification_context([method("bytes | None")]))
        assert outcome.reason.code is ReasonCode.TYPE_NOT_COMPARABLE

    def test_differing_qualification_is_not_a_contradiction(self):
        outcome = RULE.evaluate(claim("Response"), verification_context([method("http.Response")]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.TYPE_NOT_COMPARABLE

    def test_an_unresolved_subject_never_reaches_the_type_comparison(self):
        outcome = RULE.evaluate(
            make_claim(
                kind=ClaimKind.RETURN_TYPE, subject="requests.get", asserted_value="bytes"
            ),
            verification_context([]),
        )
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.UNRESOLVED_UNOWNED

    def test_a_subject_with_no_signature_abstains(self):
        cls = make_symbol(qualified_name="mypkg.client.Client", kind=SymbolKind.CLASS)
        outcome = RULE.evaluate(
            make_claim(
                kind=ClaimKind.RETURN_TYPE, subject="mypkg.client.Client", asserted_value="bytes"
            ),
            verification_context([cls]),
        )
        assert outcome.reason.code is ReasonCode.NOT_CALLABLE
