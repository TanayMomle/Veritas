"""The comparisons more than one rule needs, written once.

A documented parameter that is not declared, and a documented default that does
not match, are each checked by two rules: on their own claim, and again as one
element of a documented call signature. Two implementations of either would be
two answers, and the one that drifted would be the one nobody tested.

Both comparisons below encode the same two-part discipline:

**State decides the verdict.** The head declaration either has the parameter or
it does not; the declared default either is a literal equal to the documented one
or it is not. A verdict never waits for a diff, which is what lets a full scan
find anything at all.

**A change explains it.** When the diff recorded why the state differs -
``PARAMETER_RENAMED``, ``PARAMETER_REMOVED``, ``DEFAULT_CHANGED`` - the change is
attached and the reason names it, so the ``because:`` line is the author's actual
edit rather than a rule's paraphrase. On a full scan there is nothing to attach
and the verdict is unchanged.

One guard outranks both, and it is checked first: **a callable that accepts
``**kwargs`` cannot be shown to lack a keyword.** A parameter that is not
declared may still be accepted and forwarded, so its absence from the signature
is not a contradiction - even when the diff says it was explicitly removed, since
the removal may be exactly the refactor that moved it into the forwarded bag.
That is a real finding given up, and it is given up on purpose.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from veritas.analysis.verification import evidence
from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.literals import values_agree
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.signatures import CallableView
from veritas.core.models.changes import ChangeKind, SemanticChange
from veritas.core.models.symbols import Parameter

__all__ = ["default_comparison", "first_change", "parameter_absence"]


def first_change(
    changes: Sequence[SemanticChange],
    kind: ChangeKind,
    matches: Callable[[SemanticChange], bool],
) -> SemanticChange | None:
    """Return the first change of ``kind`` that ``matches``, or ``None``."""
    return next(
        (change for change in changes if change.kind is kind and matches(change)), None
    )


def parameter_absence(
    context: VerificationContext, view: CallableView, *, target: str
) -> Outcome:
    """Return what it means that ``view`` declares no parameter called ``target``.

    Called only once the lookup has already failed. Returns a contradiction when
    the absence is provable, and an abstention when the interface is open enough
    that it is not.
    """
    symbol = view.symbol.qualified_name
    if view.accepts_var_keyword:
        return Outcome.abstained(
            Reason.of(ReasonCode.ABSORBED_BY_VAR_KEYWORD, symbol=symbol, target=target)
        )

    changes = context.changes_for(view.symbol.qualified_name)
    rename = first_change(
        changes, ChangeKind.PARAMETER_RENAMED, lambda change: change.before == target
    )
    if rename is not None and rename.after is not None:
        return Outcome.broken(
            Reason.of(
                ReasonCode.PARAMETER_RENAMED, symbol=symbol, target=target, actual=rename.after
            ),
            evidence=(
                evidence.declaration(view.symbol, documented=target, actual=rename.after),
                evidence.from_change(rename, location=view.symbol.location),
            ),
            changes=(rename,),
        )

    removal = first_change(
        changes, ChangeKind.PARAMETER_REMOVED, lambda change: change.target == target
    )
    if removal is not None:
        return Outcome.broken(
            Reason.of(ReasonCode.PARAMETER_REMOVED, symbol=symbol, target=target),
            evidence=(
                evidence.declaration(view.symbol, documented=target, actual=None),
                evidence.from_change(removal, location=view.symbol.location),
            ),
            changes=(removal,),
        )

    return Outcome.broken(
        Reason.of(ReasonCode.PARAMETER_ABSENT, symbol=symbol, target=target),
        evidence=(
            evidence.declaration(
                view.symbol,
                documented=target,
                actual=", ".join(view.declared.names) or "no parameters",
            ),
        ),
    )


def default_comparison(
    context: VerificationContext,
    view: CallableView,
    parameter: Parameter,
    *,
    documented: str,
) -> Outcome:
    """Return what the declared default says about the documented one."""
    symbol = view.symbol.qualified_name
    if parameter.default is None:
        if not parameter.is_required:
            return Outcome.abstained(
                Reason.of(
                    ReasonCode.DEFAULT_NOT_APPLICABLE, symbol=symbol, target=parameter.name
                )
            )
        return Outcome.broken(
            Reason.of(
                ReasonCode.DEFAULT_ABSENT,
                symbol=symbol,
                target=parameter.name,
                documented=documented,
            ),
            evidence=(
                evidence.declaration(
                    view.symbol, documented=documented, actual=parameter.render()
                ),
            ),
        )

    agreement = values_agree(documented, parameter.default)
    if agreement is None:
        return Outcome.abstained(
            Reason.of(
                ReasonCode.VALUE_NOT_COMPARABLE, documented=documented, actual=parameter.default
            )
        )
    if agreement:
        return Outcome.consistent(
            Reason.of(
                ReasonCode.DEFAULT_AGREES,
                symbol=symbol,
                target=parameter.name,
                actual=parameter.default,
            ),
            evidence=(
                evidence.declaration(
                    view.symbol, documented=documented, actual=parameter.default
                ),
            ),
        )

    changed = first_change(
        context.changes_for(view.symbol.qualified_name),
        ChangeKind.DEFAULT_CHANGED,
        lambda change: change.target == parameter.name,
    )
    citations = [
        evidence.declaration(view.symbol, documented=documented, actual=parameter.default)
    ]
    if changed is not None:
        citations.append(evidence.from_change(changed, location=view.symbol.location))
    return Outcome.broken(
        Reason.of(
            ReasonCode.DEFAULT_MISMATCH,
            symbol=symbol,
            target=parameter.name,
            documented=documented,
            actual=parameter.default,
        ),
        evidence=tuple(citations),
        changes=() if changed is None else (changed,),
    )
