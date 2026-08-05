"""V007 - a documented endpoint is not declared on the handler that names it.

Route coverage is narrow before this rule runs, and the narrowing is phase 2's:
``Claim.subject`` must be a resolvable dotted reference and ``POST /v1/users`` is
not one, so a route becomes a claim only where the documentation names the
handler beside the endpoint (``docs/progress.md``, debt item 9). Most real
documentation does not. Every route claim that does exist therefore arrives with
a symbol to be about, and this rule never has to guess which handler an endpoint
belongs to.

The verification is exact rather than textual. Phase 1 indexes a route as
``handler[METHOD /path]`` and phase 2 writes ``METHOD /path`` the same way, so the
comparison is between two strings that two layers agreed on rather than between a
sentence and a decorator.

One abstention is the whole of this rule's caution: **a handler that declares no
route at all proves nothing.** Frameworks register routes in ways the parser does
not walk - ``app.add_url_rule(...)``, a router included from elsewhere, a
decorator built at runtime - and a handler with no decorator is indistinguishable
from a handler registered somewhere else. A break is reported only when the
handler demonstrably declares routes and the documented one is not among them.
"""

from __future__ import annotations

from veritas.analysis.verification import evidence
from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.rules.base import VerificationRule
from veritas.analysis.verification.rules.comparisons import first_change
from veritas.analysis.verification.rules.subject import documented_value, locate
from veritas.core.models.changes import ChangeKind
from veritas.core.models.claims import Claim, ClaimKind
from veritas.core.models.findings import Evidence

__all__ = ["RouteRule"]


class RouteRule(VerificationRule):
    """Answers whether a documented endpoint is still declared."""

    @property
    def rule_id(self) -> str:
        return "V007-route-missing"

    @property
    def description(self) -> str:
        return (
            "Reports a documented route as broken when its handler declares routes and the "
            "documented one is not among them; a handler declaring none is an abstention."
        )

    @property
    def supported_kinds(self) -> frozenset[ClaimKind]:
        return frozenset({ClaimKind.ROUTE})

    @property
    def supported_changes(self) -> frozenset[ChangeKind]:
        return frozenset({ChangeKind.SYMBOL_REMOVED, ChangeKind.SYMBOL_RENAMED})

    def evaluate(self, claim: Claim, context: VerificationContext) -> Outcome:
        located = locate(claim, context)
        if isinstance(located, Outcome):
            return located

        handler = located.qualified_name
        declared = context.routes_for(handler)
        if not declared:
            return Outcome.abstained(
                Reason.of(ReasonCode.NOT_A_ROUTE_HANDLER, symbol=handler)
            )

        documented = documented_value(claim)
        match = next((route for route in declared if route.value == documented), None)
        if match is not None:
            return Outcome.consistent(
                Reason.of(ReasonCode.ROUTE_PRESENT, symbol=handler, documented=documented),
                evidence=(evidence.declaration(match, documented=documented, actual=match.value),),
            )

        present = ", ".join(route.value for route in declared if route.value)
        removed = first_change(
            context.changes_for(f"{handler}[{documented}]"),
            ChangeKind.SYMBOL_REMOVED,
            lambda _: True,
        )
        citations: list[Evidence] = [
            evidence.declaration(located, documented=documented, actual=present)
        ]
        if removed is not None:
            citations.append(evidence.from_change(removed, location=located.location))
        return Outcome.broken(
            Reason.of(
                ReasonCode.ROUTE_ABSENT,
                symbol=handler,
                documented=documented,
                actual=present,
            ),
            evidence=tuple(citations),
            changes=() if removed is None else (removed,),
        )
