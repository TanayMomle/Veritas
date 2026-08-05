"""V005 - a documented constant is not bound to the documented value.

"The default timeout is ``30``" is the shape of claim readers act on without
checking, and the shape most likely to be left behind by a one-line edit. It is
also the easiest to get wrong, because a constant is stored as the source text it
was written as: ``TIMEOUT = DEFAULT_SECONDS`` and ``TIMEOUT = 30`` are different
text and may be the same number.

So the same discipline as everywhere else - literal against literal, abstain
otherwise - plus one guard specific to this kind: the subject must resolve to a
symbol the parser indexed as a **constant**. A documented value about a function
or a class is a claim this rule has no business answering, and saying so is more
useful than comparing a value against a symbol that binds none.
"""

from __future__ import annotations

from veritas.analysis.verification import evidence
from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.literals import values_agree
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.rules.base import VerificationRule
from veritas.analysis.verification.rules.comparisons import first_change
from veritas.analysis.verification.rules.subject import documented_value, locate
from veritas.core.models.changes import ChangeKind
from veritas.core.models.claims import Claim, ClaimKind
from veritas.core.models.findings import Evidence
from veritas.core.models.symbols import SymbolKind

__all__ = ["ConstantValueRule"]


class ConstantValueRule(VerificationRule):
    """Answers whether a documented constant still holds the documented value."""

    @property
    def rule_id(self) -> str:
        return "V005-constant-mismatch"

    @property
    def description(self) -> str:
        return (
            "Compares a documented constant value with the value the declaration binds, when "
            "both are literals."
        )

    @property
    def supported_kinds(self) -> frozenset[ClaimKind]:
        return frozenset({ClaimKind.CONSTANT_VALUE})

    @property
    def supported_changes(self) -> frozenset[ChangeKind]:
        return frozenset(
            {
                ChangeKind.CONSTANT_VALUE_CHANGED,
                ChangeKind.SYMBOL_REMOVED,
                ChangeKind.SYMBOL_RENAMED,
            }
        )

    def evaluate(self, claim: Claim, context: VerificationContext) -> Outcome:
        located = locate(claim, context)
        if isinstance(located, Outcome):
            return located
        if located.kind is not SymbolKind.CONSTANT:
            return Outcome.abstained(
                Reason.of(
                    ReasonCode.NOT_A_CONSTANT,
                    subject=claim.subject,
                    symbol=located.qualified_name,
                    kind=located.kind.value,
                )
            )
        declared = located.value
        if declared is None:
            return Outcome.abstained(
                Reason.of(ReasonCode.NO_DECLARED_VALUE, symbol=located.qualified_name)
            )

        documented = documented_value(claim)
        agreement = values_agree(documented, declared)
        if agreement is None:
            return Outcome.abstained(
                Reason.of(
                    ReasonCode.VALUE_NOT_COMPARABLE, documented=documented, actual=declared
                )
            )
        if agreement:
            return Outcome.consistent(
                Reason.of(
                    ReasonCode.CONSTANT_AGREES,
                    symbol=located.qualified_name,
                    actual=declared,
                ),
                evidence=(
                    evidence.declaration(located, documented=documented, actual=declared),
                ),
            )

        changed = first_change(
            context.changes_for(located.qualified_name),
            ChangeKind.CONSTANT_VALUE_CHANGED,
            lambda _: True,
        )
        citations: list[Evidence] = [
            evidence.declaration(located, documented=documented, actual=declared)
        ]
        if changed is not None:
            citations.append(evidence.from_change(changed, location=located.location))
        return Outcome.broken(
            Reason.of(
                ReasonCode.CONSTANT_MISMATCH,
                symbol=located.qualified_name,
                documented=documented,
                actual=declared,
            ),
            evidence=tuple(citations),
            changes=() if changed is None else (changed,),
        )
