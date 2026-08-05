"""V002 - a documented parameter is not part of the interface.

Unlike a positional argument in an example, a parameter claim names a parameter
*deliberately*: a docstring's ``Args:`` entry, a table row under a heading, a
keyword written in a call. The name is the assertion, so comparing it by name is
comparing what the author actually wrote.

The lookup uses the **declared** signature, receiver included. Documentation that
does mention ``self`` therefore matches rather than being reported as a parameter
the code does not have - the binding rule exists to fix an arity problem, and
applying it to a name lookup would create a different one.

Absence is delegated to
:func:`~veritas.analysis.verification.rules.comparisons.parameter_absence`, which
is where the ``**kwargs`` guard and the change-backed explanations live, shared
with the signature rule so the two cannot drift.
"""

from __future__ import annotations

from veritas.analysis.verification import evidence
from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.rules.base import VerificationRule
from veritas.analysis.verification.rules.comparisons import parameter_absence
from veritas.analysis.verification.rules.subject import (
    documented_target,
    locate,
    require_callable,
)
from veritas.core.models.changes import ChangeKind
from veritas.core.models.claims import Claim, ClaimKind

__all__ = ["ParameterExistsRule"]


class ParameterExistsRule(VerificationRule):
    """Answers whether a documented parameter is declared."""

    @property
    def rule_id(self) -> str:
        return "V002-parameter-missing"

    @property
    def description(self) -> str:
        return (
            "Reports a documented parameter as broken when the declaration names no such "
            "parameter and accepts no arbitrary keyword arguments."
        )

    @property
    def supported_kinds(self) -> frozenset[ClaimKind]:
        return frozenset({ClaimKind.PARAMETER_EXISTS})

    @property
    def supported_changes(self) -> frozenset[ChangeKind]:
        return frozenset(
            {
                ChangeKind.PARAMETER_REMOVED,
                ChangeKind.PARAMETER_RENAMED,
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

        target = documented_target(claim)
        parameter = view.parameter(target)
        if parameter is None:
            return parameter_absence(context, view, target=target)
        return Outcome.consistent(
            Reason.of(
                ReasonCode.PARAMETER_PRESENT,
                symbol=view.symbol.qualified_name,
                target=target,
            ),
            evidence=(
                evidence.declaration(
                    view.symbol, documented=target, actual=parameter.render()
                ),
            ),
        )
