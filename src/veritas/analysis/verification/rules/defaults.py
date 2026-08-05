"""V003 - a documented default is not the default the code declares.

The comparison is literal against literal, and never text against text. The
symbol table stores ``timeout=DEFAULT_TIMEOUT`` and ``timeout=30`` as the source
text they were written as, precisely so the two stay distinguishable; comparing
those strings to a documented ``30`` would call one of them a break because of
how it was spelled. So when either side names a value instead of stating one,
this rule abstains
(:mod:`~veritas.analysis.verification.literals` decides which is which).

A parameter that is **required** while a default is documented is a contradiction
of a different shape, and a safe one: required and defaulted are unambiguous in
the declaration, and no spelling is involved.

When the parameter is not declared at all, this rule **abstains and says so**
rather than reporting it. Every construct that produces a default claim -
a docstring field, a table row with a ``Default`` column - produces a parameter
claim on the same line, and ``V002`` answers that one. Reporting both would put
two comments on one line about one mistake, which is the noise ADR 0005 spends
its fifth rule preventing. The coupling is real and is the price of that: if a
future extractor emits a default claim with no parameter claim beside it, this
becomes a false negative rather than a wrong finding.
"""

from __future__ import annotations

from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.rules.base import VerificationRule
from veritas.analysis.verification.rules.comparisons import default_comparison
from veritas.analysis.verification.rules.subject import (
    documented_target,
    documented_value,
    locate,
    require_callable,
)
from veritas.core.models.changes import ChangeKind
from veritas.core.models.claims import Claim, ClaimKind

__all__ = ["DefaultValueRule"]


class DefaultValueRule(VerificationRule):
    """Answers whether a documented default matches the declared one."""

    @property
    def rule_id(self) -> str:
        return "V003-default-mismatch"

    @property
    def description(self) -> str:
        return (
            "Compares a documented default with the declared one when both are literals, and "
            "reports a required parameter documented as having a default."
        )

    @property
    def supported_kinds(self) -> frozenset[ClaimKind]:
        return frozenset({ClaimKind.DEFAULT_VALUE})

    @property
    def supported_changes(self) -> frozenset[ChangeKind]:
        return frozenset(
            {
                ChangeKind.DEFAULT_CHANGED,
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
            if view.accepts_var_keyword:
                return Outcome.abstained(
                    Reason.of(
                        ReasonCode.ABSORBED_BY_VAR_KEYWORD,
                        symbol=view.symbol.qualified_name,
                        target=target,
                    )
                )
            return Outcome.abstained(
                Reason.of(
                    ReasonCode.PARAMETER_ABSENT_DEFERRED,
                    symbol=view.symbol.qualified_name,
                    target=target,
                )
            )
        return default_comparison(
            context, view, parameter, documented=documented_value(claim)
        )
