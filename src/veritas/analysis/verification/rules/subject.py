"""Getting from a claim to the thing it is about, or stopping before guessing.

Every rule begins the same way, and it is the step where a documentation checker
earns most of its false positives. Four things can happen when a claim's subject
is looked up, and only one of them lets a rule continue:

**Exactly one symbol.** The claim can be checked. The symbol is returned.

**Several symbols.** ``fetch`` matches three classes. A rule must abstain: a
confident finding derived from the wrong ``fetch`` is worse than no finding, and
choosing by position or by proximity is choosing at random with extra steps. The
candidates are cited so a reader can disambiguate.

**Nothing, and the diff says why.** The symbol resolved at base, and a recorded
``SYMBOL_REMOVED`` or ``SYMBOL_RENAMED`` names it. This is the one path to a
contradiction about existence, and it is deliberately the only one: a class may
inherit the member documentation names, and a package may re-export it under a
name the symbol table does not index (``docs/progress.md``, debt item 4), so
"absent from the head table" on its own proves nothing.

**Nothing, and nothing explains it.** Abstain. Which abstention depends on
whether the reference is rooted in a package this repository declares - the
distinction that stops ``requests.get`` and an unbound doctest receiver from
being reported as deleted symbols (debt item 8). Both abstain; only one of them
is a coverage gap worth chasing.

The value accessors at the bottom exist because
:class:`~veritas.core.models.claims.Claim` types its optional fields as optional
while validating that each kind supplies the ones it needs. The guards are
therefore unreachable, and are marked as such rather than being written as
defensive fallbacks that quietly produce a claim about nothing.
"""

from __future__ import annotations

from veritas.analysis.docs.linker import LinkStatus
from veritas.analysis.verification import evidence
from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.rules.comparisons import first_change
from veritas.analysis.verification.signatures import CallableView, callable_view
from veritas.core.models.changes import ChangeKind
from veritas.core.models.claims import Claim
from veritas.core.models.symbols import Signature, Symbol
from veritas.shared.errors import DomainValidationError

__all__ = [
    "documented_signature",
    "documented_target",
    "documented_value",
    "locate",
    "require_callable",
]


def locate(claim: Claim, context: VerificationContext) -> Symbol | Outcome:
    """Return the symbol ``claim`` is about, or the outcome that ends the rule."""
    resolution = context.resolve(claim.subject)
    if resolution.status is LinkStatus.RESOLVED and resolution.symbol is not None:
        return resolution.symbol
    if resolution.status is LinkStatus.AMBIGUOUS:
        return Outcome.abstained(
            Reason.of(
                ReasonCode.AMBIGUOUS_REFERENCE,
                subject=claim.subject,
                count=len(resolution.candidates),
                candidates=", ".join(resolution.names),
            ),
            evidence=tuple(evidence.candidate(symbol) for symbol in resolution.candidates),
        )

    departure = _departure(claim, context)
    if departure is not None:
        return departure
    code = (
        ReasonCode.UNRESOLVED_IN_SCOPE
        if context.owns(claim.subject)
        else ReasonCode.UNRESOLVED_UNOWNED
    )
    return Outcome.abstained(
        Reason.of(code, subject=claim.subject, root=claim.subject.partition(".")[0])
    )


def require_callable(
    claim: Claim,
    symbol: Symbol,
    context: VerificationContext,
    *,
    documented: Signature | None = None,
) -> CallableView | Outcome:
    """Return the callable ``symbol`` denotes, or the abstention that it is none.

    A claim about a class is answered against the constructor the class
    declares. Where it declares none, the constructor is inherited from a base
    the symbol table does not record, and there is nothing here to compare
    against - which is an abstention, not an absence.
    """
    view = callable_view(symbol, context.symbols, documented=documented)
    if view is None:
        return Outcome.abstained(
            Reason.of(
                ReasonCode.NOT_CALLABLE,
                subject=claim.subject,
                symbol=symbol.qualified_name,
            )
        )
    return view


def documented_signature(claim: Claim) -> Signature:
    """Return the signature the claim states."""
    if claim.asserted_signature is None:  # pragma: no cover - Claim requires one
        raise DomainValidationError(
            "Claim kind guarantees a signature", kind=claim.kind.value
        )
    return claim.asserted_signature


def documented_value(claim: Claim) -> str:
    """Return the scalar the claim states."""
    if claim.asserted_value is None:  # pragma: no cover - Claim requires one
        raise DomainValidationError("Claim kind guarantees a value", kind=claim.kind.value)
    return claim.asserted_value


def documented_target(claim: Claim) -> str:
    """Return the nested element the claim is about."""
    if claim.target is None:  # pragma: no cover - Claim requires one
        raise DomainValidationError("Claim kind guarantees a target", kind=claim.kind.value)
    return claim.target


def _departure(claim: Claim, context: VerificationContext) -> Outcome | None:
    """Return the contradiction a recorded departure proves, or ``None``."""
    resolution = context.resolve_at_base(claim.subject)
    symbol = resolution.symbol
    if symbol is None:
        return None
    changes = context.changes_for(symbol.qualified_name)

    rename = first_change(
        changes,
        ChangeKind.SYMBOL_RENAMED,
        lambda change: change.previous_qualified_name == symbol.qualified_name,
    )
    if rename is not None:
        return Outcome.broken(
            Reason.of(
                ReasonCode.SYMBOL_RENAMED,
                subject=claim.subject,
                actual=rename.qualified_name,
            ),
            evidence=(
                evidence.absence(symbol, documented=claim.subject),
                evidence.from_change(rename, location=symbol.location),
            ),
            changes=(rename,),
        )

    removal = first_change(
        changes,
        ChangeKind.SYMBOL_REMOVED,
        lambda change: change.qualified_name == symbol.qualified_name,
    )
    if removal is not None:
        return Outcome.broken(
            Reason.of(
                ReasonCode.SYMBOL_REMOVED,
                subject=claim.subject,
                previous=symbol.qualified_name,
            ),
            evidence=(evidence.absence(symbol, documented=claim.subject),),
            changes=(removal,),
        )
    return None
