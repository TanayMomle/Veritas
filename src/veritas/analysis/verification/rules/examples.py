"""V008 - a documented usage example calls something that is not there.

A usage-shaped call - ``client.fetch("https://…", timeout=30)`` - puts real
values in positional slots, so phase 2 records no signature for it: there is no
honest name for an argument spelled as a literal, and inventing one would put a
fabricated parameter into a claim. The keywords it carries became parameter
claims of their own, and those are answered by ``V002``.

What is left for this rule is exactly one fact: **the example calls something
that exists and is callable.** That is a narrow claim, and it is the only one
deterministically available. In particular this rule does not conclude that a
subject resolving to a constant or a module makes the example wrong - a constant
may hold a callable, and saying otherwise would need to evaluate it.

The narrowness is the point. A usage-example rule that tried to check arguments
would be re-deriving the parameter claims that already exist, and reporting the
same mistake twice on one line.
"""

from __future__ import annotations

from veritas.analysis.verification import evidence
from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.rules.base import VerificationRule
from veritas.analysis.verification.rules.subject import locate, require_callable
from veritas.core.models.changes import ChangeKind
from veritas.core.models.claims import Claim, ClaimKind

__all__ = ["UsageExampleRule"]


class UsageExampleRule(VerificationRule):
    """Answers whether a documented example still calls something that exists."""

    @property
    def rule_id(self) -> str:
        return "V008-example-mismatch"

    @property
    def description(self) -> str:
        return (
            "Checks that a documented example calls a symbol that is declared and callable; "
            "the arguments it passes are answered by the parameter claims taken from it."
        )

    @property
    def supported_kinds(self) -> frozenset[ClaimKind]:
        return frozenset({ClaimKind.USAGE_EXAMPLE})

    @property
    def supported_changes(self) -> frozenset[ChangeKind]:
        return frozenset({ChangeKind.SYMBOL_REMOVED, ChangeKind.SYMBOL_RENAMED})

    def evaluate(self, claim: Claim, context: VerificationContext) -> Outcome:
        located = locate(claim, context)
        if isinstance(located, Outcome):
            return located
        view = require_callable(claim, located, context)
        if isinstance(view, Outcome):
            return view
        return Outcome.consistent(
            Reason.of(ReasonCode.EXAMPLE_RESOLVES, symbol=view.symbol.qualified_name),
            evidence=(evidence.declaration(view.symbol),),
        )
