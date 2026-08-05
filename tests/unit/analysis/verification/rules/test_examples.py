"""V008 - an example is checked for the one fact it carries deterministically."""

from __future__ import annotations

from tests.factories import make_change, make_claim, make_parameter, make_signature, make_symbol
from tests.verification import verification_context
from veritas.analysis.verification.reasons import ReasonCode
from veritas.analysis.verification.rules import UsageExampleRule
from veritas.core.models import ChangeKind, Claim, ClaimKind, Symbol, SymbolKind, Verdict

RULE = UsageExampleRule()


def claim(subject: str = "mypkg.client.Client.fetch") -> Claim:
    return make_claim(kind=ClaimKind.USAGE_EXAMPLE, subject=subject)


def method(name: str = "mypkg.client.Client.fetch") -> Symbol:
    return make_symbol(
        qualified_name=name,
        kind=SymbolKind.METHOD,
        signature=make_signature(make_parameter(name="self")),
    )


class TestAgreement:
    def test_an_example_calling_a_declared_callable_is_consistent(self):
        outcome = RULE.evaluate(claim(), verification_context([method()]))
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT
        assert outcome.reason.code is ReasonCode.EXAMPLE_RESOLVES

    def test_constructing_a_class_is_checked_against_its_constructor(self):
        cls = make_symbol(qualified_name="mypkg.client.Client", kind=SymbolKind.CLASS)
        constructor = method("mypkg.client.Client.__init__")
        outcome = RULE.evaluate(
            claim("mypkg.client.Client"), verification_context([cls, constructor])
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT


class TestContradiction:
    def test_a_removed_callee_is_broken(self):
        context = verification_context(
            [],
            base=[method()],
            changes=[
                make_change(
                    kind=ChangeKind.SYMBOL_REMOVED, qualified_name="mypkg.client.Client.fetch"
                )
            ],
        )
        outcome = RULE.evaluate(claim(), context)
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.SYMBOL_REMOVED


class TestAbstention:
    def test_a_class_with_an_inherited_constructor_abstains(self):
        cls = make_symbol(qualified_name="mypkg.client.Client", kind=SymbolKind.CLASS)
        outcome = RULE.evaluate(claim("mypkg.client.Client"), verification_context([cls]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.NOT_CALLABLE

    def test_a_constant_that_may_hold_a_callable_is_not_contradicted(self):
        constant = make_symbol(
            qualified_name="mypkg.client.handler", kind=SymbolKind.CONSTANT, value="Client()"
        )
        outcome = RULE.evaluate(claim("mypkg.client.handler"), verification_context([constant]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.NOT_CALLABLE

    def test_an_unbound_receiver_nobody_constructs_is_never_a_deletion(self):
        outcome = RULE.evaluate(claim("client.fetch"), verification_context([method()]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.UNRESOLVED_UNOWNED
