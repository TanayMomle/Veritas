"""V004 - a documented return type is not the one the code declares.

Two guards make this narrow enough to be safe, and both give up real findings.

**No annotation, no verdict.** A ``Returns: bytes`` section on a function with no
return annotation contradicts nothing the parser can see. This is the common
case in real code, so most return-type claims abstain, and that is the honest
result rather than a disappointing one.

**Only simple types are compared.** ``int`` against ``str`` is a contradiction
anyone can check. ``list[str]`` against ``Sequence[str]`` is a modelling choice -
documentation naming the concrete type an abstract annotation permits is not
wrong - and ``Client`` against ``mypkg.Client`` is one name written at two levels
of qualification. Subscripts, unions and differing qualification all abstain
(:mod:`~veritas.analysis.verification.literals`).
"""

from __future__ import annotations

from veritas.analysis.verification import evidence
from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.literals import types_agree
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.rules.base import VerificationRule
from veritas.analysis.verification.rules.comparisons import first_change
from veritas.analysis.verification.rules.subject import (
    documented_value,
    locate,
    require_callable,
)
from veritas.core.models.changes import ChangeKind
from veritas.core.models.claims import Claim, ClaimKind
from veritas.core.models.findings import Evidence

__all__ = ["ReturnTypeRule"]


class ReturnTypeRule(VerificationRule):
    """Answers whether a documented return type matches the declared annotation."""

    @property
    def rule_id(self) -> str:
        return "V004-return-type-mismatch"

    @property
    def description(self) -> str:
        return (
            "Compares a documented return type with the declared annotation when both are "
            "simple type expressions; an unannotated declaration contradicts nothing."
        )

    @property
    def supported_kinds(self) -> frozenset[ClaimKind]:
        return frozenset({ClaimKind.RETURN_TYPE})

    @property
    def supported_changes(self) -> frozenset[ChangeKind]:
        return frozenset(
            {
                ChangeKind.RETURN_TYPE_CHANGED,
                ChangeKind.SYMBOL_REMOVED,
                ChangeKind.SYMBOL_RENAMED,
            }
        )

    def evaluate(self, claim: Claim, context: VerificationContext) -> Outcome:
        located = locate(claim, context)
        if isinstance(located, Outcome):
            return located
        view = require_callable(claim, located, context)
        if isinstance(view, Outcome):
            return view

        documented = documented_value(claim)
        declared = view.declared.return_annotation
        if declared is None:
            return Outcome.abstained(
                Reason.of(
                    ReasonCode.NO_RETURN_ANNOTATION, symbol=view.symbol.qualified_name
                )
            )

        agreement = types_agree(documented, declared)
        if agreement is None:
            return Outcome.abstained(
                Reason.of(
                    ReasonCode.TYPE_NOT_COMPARABLE, documented=documented, actual=declared
                )
            )
        if agreement:
            return Outcome.consistent(
                Reason.of(
                    ReasonCode.RETURN_TYPE_AGREES,
                    symbol=view.symbol.qualified_name,
                    actual=declared,
                ),
                evidence=(
                    evidence.declaration(
                        view.symbol, documented=documented, actual=declared
                    ),
                ),
            )

        changed = first_change(
            context.changes_for(view.symbol.qualified_name),
            ChangeKind.RETURN_TYPE_CHANGED,
            lambda _: True,
        )
        citations: list[Evidence] = [
            evidence.declaration(view.symbol, documented=documented, actual=declared)
        ]
        if changed is not None:
            citations.append(evidence.from_change(changed, location=view.symbol.location))
        return Outcome.broken(
            Reason.of(
                ReasonCode.RETURN_TYPE_MISMATCH,
                symbol=view.symbol.qualified_name,
                documented=documented,
                actual=declared,
            ),
            evidence=tuple(citations),
            changes=() if changed is None else (changed,),
        )
