"""V001 - a documented call no longer matches the interface.

The headline finding, and the composite one: a signature claim is several
assertions written as one call, and they are not all worth the same.

**A keyword is an assertion; a positional is a placeholder.** Phase 2 only builds
a signature claim when every positional argument is a bare identifier, because
that is how an author documents an *interface* rather than a use of one. But the
identifier they chose is theirs: ``fetch(address, timeout=30)`` documenting
``def fetch(self, url, timeout=30)`` is loose prose, not a false statement about
a parameter called ``address``. A keyword is different - the author wrote
``timeout=`` because that is the name a caller must type.

So a documented keyword whose name is not declared is a contradiction; a
documented positional whose name is not declared is an abstention. What the
positionals *do* assert is countable: how many of them there are, and in what
order the ones that did match appear. Both are checked, and both are facts about
a call a reader would copy.

**Parameter kinds are not compared.** Extraction records every documented keyword
as ``KEYWORD_ONLY`` and every documented positional as ``POSITIONAL_OR_KEYWORD``,
because that is the shape of the *call*, not a claim about the declaration.
Comparing those to the declared kinds would report a mismatch on every correctly
documented function. This rule reads the documented kind only as the record of
how the argument was written, which is the sole thing it means.

**One claim, one finding.** Several elements can disagree at once; the first
contradiction is reported, in a fixed order - each keyword argument as written,
name before default, then the positional arity, then the positional ordering.
And a signature is called consistent only when *every* element was checked and
agreed: a claim with one element verified and another unverifiable is
unverifiable, not consistent.
"""

from __future__ import annotations

from veritas.analysis.verification import evidence
from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.rules.base import VerificationRule
from veritas.analysis.verification.rules.comparisons import default_comparison, parameter_absence
from veritas.analysis.verification.rules.subject import (
    documented_signature,
    locate,
    require_callable,
)
from veritas.analysis.verification.signatures import CallableView
from veritas.core.models.changes import ChangeKind
from veritas.core.models.claims import Claim, ClaimKind
from veritas.core.models.findings import Verdict
from veritas.core.models.symbols import Parameter, ParameterKind, Signature

__all__ = ["SignatureRule"]

_MIN_ORDERED = 2


class SignatureRule(VerificationRule):
    """Answers whether a documented call still matches the declaration."""

    @property
    def rule_id(self) -> str:
        return "V001-signature-mismatch"

    @property
    def description(self) -> str:
        return (
            "Compares a documented call with the declaration it names: keyword names and "
            "defaults are assertions, positional names are placeholders, arity and order are "
            "facts."
        )

    @property
    def supported_kinds(self) -> frozenset[ClaimKind]:
        return frozenset({ClaimKind.SIGNATURE})

    @property
    def supported_changes(self) -> frozenset[ChangeKind]:
        # Arity and ordering are contradicted by head state alone, so no change
        # is ever cited for them - ``PARAMETER_ADDED`` and ``PARAMETER_REORDERED``
        # are deliberately absent rather than aspirational.
        return frozenset(
            {
                ChangeKind.PARAMETER_REMOVED,
                ChangeKind.PARAMETER_RENAMED,
                ChangeKind.DEFAULT_CHANGED,
                ChangeKind.SYMBOL_REMOVED,
                ChangeKind.SYMBOL_RENAMED,
            }
        )

    def evaluate(self, claim: Claim, context: VerificationContext) -> Outcome:
        documented = documented_signature(claim)
        located = locate(claim, context)
        if isinstance(located, Outcome):
            return located
        view = require_callable(claim, located, context, documented=documented)
        if isinstance(view, Outcome):
            return view

        contradictions: list[Outcome] = []
        abstentions: list[Reason] = []
        _record(
            _keywords(context, view, documented), contradictions=contradictions, reasons=abstentions
        )
        _record(
            _positionals(view, documented), contradictions=contradictions, reasons=abstentions
        )

        if contradictions:
            return contradictions[0]
        if abstentions:
            return Outcome.abstained(abstentions[0])
        return Outcome.consistent(
            Reason.of(ReasonCode.SIGNATURE_AGREES, symbol=view.symbol.qualified_name),
            evidence=(
                evidence.declaration(
                    view.symbol,
                    documented=documented.render(name=claim.subject),
                    actual=view.declared.render(name=view.symbol.qualified_name),
                ),
            ),
        )


def _keywords(
    context: VerificationContext, view: CallableView, documented: Signature
) -> list[Outcome]:
    """Return an outcome for every argument the documentation wrote by name."""
    outcomes: list[Outcome] = []
    for parameter in documented.parameters:
        if parameter.kind is not ParameterKind.KEYWORD_ONLY:
            continue
        declared = view.parameter(parameter.name)
        if declared is None:
            outcomes.append(parameter_absence(context, view, target=parameter.name))
            continue
        if parameter.default is not None:
            outcomes.append(
                default_comparison(context, view, declared, documented=parameter.default)
            )
    return outcomes


def _positionals(view: CallableView, documented: Signature) -> list[Outcome]:
    """Return an outcome for the shape of the documented positional arguments."""
    positional = [
        parameter
        for parameter in documented.parameters
        if parameter.kind is not ParameterKind.KEYWORD_ONLY
    ]
    if not positional:
        return []

    outcomes: list[Outcome] = [
        Outcome.abstained(
            Reason.of(
                ReasonCode.POSITIONAL_PLACEHOLDER,
                target=parameter.name,
                symbol=view.symbol.qualified_name,
            )
        )
        for parameter in positional
        if view.parameter(parameter.name) is None
    ]
    outcomes.extend(_arity(view, positional))
    outcomes.extend(_ordering(view, positional))
    return outcomes


def _arity(view: CallableView, positional: list[Parameter]) -> list[Outcome]:
    """Return the contradiction an impossible positional count proves.

    ``*args`` is not an abstention here. An unbounded arity *accepts* every
    documented count, so there is nothing left unchecked - the same way a
    declared parameter found by name is not made uncertain by ``**kwargs``.
    """
    if view.accepts_var_positional or len(positional) <= view.positional_capacity:
        return []
    return [
        Outcome.broken(
            Reason.of(
                ReasonCode.ARITY_EXCEEDED,
                symbol=view.symbol.qualified_name,
                actual=view.positional_capacity,
                documented=len(positional),
            ),
            evidence=(
                evidence.declaration(
                    view.symbol,
                    documented=str(len(positional)),
                    actual=str(view.positional_capacity),
                ),
            ),
        )
    ]


def _ordering(view: CallableView, positional: list[Parameter]) -> list[Outcome]:
    """Return the contradiction a shuffled positional order proves.

    Only the documented names that are declared positional parameters take part.
    A name that matched nothing is a placeholder and says nothing about order,
    and a parameter that exists only on one side shifts every index after it
    without changing any relative order.
    """
    capacity = view.positional_names
    shared = [parameter.name for parameter in positional if parameter.name in capacity]
    if len(shared) < _MIN_ORDERED:
        return []
    declared = [name for name in capacity if name in shared]
    if shared == declared:
        return []
    return [
        Outcome.broken(
            Reason.of(
                ReasonCode.PARAMETER_REORDERED,
                symbol=view.symbol.qualified_name,
                documented=", ".join(shared),
                actual=", ".join(declared),
            ),
            evidence=(
                evidence.declaration(
                    view.symbol, documented=", ".join(shared), actual=", ".join(declared)
                ),
            ),
        )
    ]


def _record(
    outcomes: list[Outcome], *, contradictions: list[Outcome], reasons: list[Reason]
) -> None:
    """Sort each element's outcome into the bucket that decides the claim.

    An agreement is recorded nowhere: the claim is consistent exactly when
    nothing contradicted it and nothing was left unchecked.
    """
    for outcome in outcomes:
        if outcome.verdict is Verdict.VERIFIED_BROKEN:
            contradictions.append(outcome)
        elif outcome.verdict is None:
            reasons.append(outcome.reason)
