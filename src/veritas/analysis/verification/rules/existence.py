"""V006 - the documented symbol is gone.

The most valuable finding Veritas can produce, and the one with the narrowest
safe path to it. "The symbol table does not contain this name" is *not* that
path, for three reasons the earlier phases wrote down rather than fixed:

* a class inherits members from bases the symbol table does not record, so a
  documented method missing from the table may be declared on a superclass;
* a package re-exporting a name is not indexed under the name it re-exports
  (``docs/progress.md``, debt item 4), so ``mypkg.Client`` resolves to nothing
  while being perfectly real;
* documentation names things this repository never owned - a third-party call in
  an example, a doctest receiver nobody constructs (debt item 8).

Each of those is indistinguishable, from inside the head table, from a deletion.
So a break here requires a *departure*: the reference resolved uniquely at the
base revision, and the diff recorded that it was removed or renamed. That is
change-backed by necessity rather than by policy, and it is the one rule in the
engine for which state evidence alone is not enough.

The cost is stated plainly: on a full scan, this rule proves nothing. It reports
agreement where the symbol is there, and abstains everywhere else.
"""

from __future__ import annotations

from veritas.analysis.verification import evidence
from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.rules.base import VerificationRule
from veritas.analysis.verification.rules.subject import locate
from veritas.core.models.changes import ChangeKind
from veritas.core.models.claims import Claim, ClaimKind

__all__ = ["SymbolExistenceRule"]


class SymbolExistenceRule(VerificationRule):
    """Answers whether a documented symbol is still declared."""

    @property
    def rule_id(self) -> str:
        return "V006-symbol-missing"

    @property
    def description(self) -> str:
        return (
            "Reports a documented symbol as broken only when it resolved at the base revision "
            "and the diff records its removal or rename; absence alone is an abstention."
        )

    @property
    def supported_kinds(self) -> frozenset[ClaimKind]:
        return frozenset({ClaimKind.SYMBOL_EXISTS})

    @property
    def supported_changes(self) -> frozenset[ChangeKind]:
        return frozenset({ChangeKind.SYMBOL_REMOVED, ChangeKind.SYMBOL_RENAMED})

    def evaluate(self, claim: Claim, context: VerificationContext) -> Outcome:
        located = locate(claim, context)
        if isinstance(located, Outcome):
            return located
        return Outcome.consistent(
            Reason.of(
                ReasonCode.SYMBOL_PRESENT,
                subject=claim.subject,
                symbol=located.qualified_name,
            ),
            evidence=(evidence.declaration(located),),
        )
