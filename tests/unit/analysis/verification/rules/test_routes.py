"""V007 - a route is a break only where the handler demonstrably declares routes."""

from __future__ import annotations

from tests.factories import make_change, make_claim, make_symbol
from tests.verification import verification_context
from veritas.analysis.verification.reasons import ReasonCode
from veritas.analysis.verification.rules import RouteRule
from veritas.core.models import ChangeKind, Claim, ClaimKind, Symbol, SymbolKind, Verdict

RULE = RouteRule()
HANDLER = "mypkg.api.create_widget"


def claim(value: str = "POST /v1/widgets", subject: str = HANDLER) -> Claim:
    return make_claim(kind=ClaimKind.ROUTE, subject=subject, asserted_value=value)


def handler(name: str = HANDLER) -> Symbol:
    return make_symbol(qualified_name=name, kind=SymbolKind.FUNCTION)


def route(value: str, name: str = HANDLER) -> Symbol:
    return make_symbol(
        qualified_name=f"{name}[{value}]", kind=SymbolKind.ROUTE, value=value, line=4
    )


class TestAgreement:
    def test_a_declared_route_is_consistent(self):
        context = verification_context([handler(), route("POST /v1/widgets")])
        outcome = RULE.evaluate(claim(), context)
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT
        assert outcome.reason.code is ReasonCode.ROUTE_PRESENT

    def test_one_handler_may_declare_several_routes(self):
        context = verification_context(
            [handler(), route("POST /v1/widgets"), route("GET /v1/widgets")]
        )
        assert RULE.evaluate(claim("GET /v1/widgets"), context).verdict is (
            Verdict.VERIFIED_CONSISTENT
        )

    def test_a_path_parameter_is_matched_literally(self):
        context = verification_context(
            [handler(), route("DELETE /v1/widgets/{id}")]
        )
        outcome = RULE.evaluate(claim("DELETE /v1/widgets/{id}"), context)
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT
        assert "{id}" in outcome.reason.message


class TestContradiction:
    def test_a_handler_declaring_other_routes_contradicts_the_documented_one(self):
        context = verification_context([handler(), route("PUT /v1/widgets")])
        outcome = RULE.evaluate(claim(), context)
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.ROUTE_ABSENT
        assert "PUT /v1/widgets" in outcome.reason.message
        assert outcome.changes == ()

    def test_a_recorded_removal_becomes_the_explanation(self):
        context = verification_context(
            [handler(), route("PUT /v1/widgets")],
            changes=[
                make_change(
                    kind=ChangeKind.SYMBOL_REMOVED,
                    qualified_name=f"{HANDLER}[POST /v1/widgets]",
                )
            ],
        )
        outcome = RULE.evaluate(claim(), context)
        assert outcome.changes[0].kind is ChangeKind.SYMBOL_REMOVED
        assert len(outcome.evidence) == 2


class TestAbstention:
    def test_a_handler_declaring_no_route_proves_nothing(self):
        outcome = RULE.evaluate(claim(), verification_context([handler()]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.NOT_A_ROUTE_HANDLER

    def test_an_unresolved_handler_never_reaches_the_route_check(self):
        outcome = RULE.evaluate(claim(subject="other.api.create"), verification_context([]))
        assert outcome.reason.code is ReasonCode.UNRESOLVED_UNOWNED

    def test_a_removed_handler_is_reported_as_a_departure(self):
        context = verification_context(
            [],
            base=[handler()],
            changes=[make_change(kind=ChangeKind.SYMBOL_REMOVED, qualified_name=HANDLER)],
        )
        outcome = RULE.evaluate(claim(), context)
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.SYMBOL_REMOVED
