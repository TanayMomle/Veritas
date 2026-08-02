"""Constructing a claim, or declining to.

Every extractor funnels through :func:`build`, which is the single place the
"skip rather than invent" rule is applied. A draft that cannot be turned into a
well-formed :class:`~veritas.core.models.Claim` - because its subject is not a
symbol reference, or because the kind requires a field the extractor could not
observe - yields ``None`` and no claim exists.

Centralising it matters more than it looks. Each extractor would otherwise
decide for itself what to do with a half-readable construct, and the
"conservative" one would be whichever author wrote it last. Here the rule is one
function, and it is tested once.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from keyword import iskeyword

from veritas.analysis.docs.provenance import ClaimProvenance, ExtractedClaim
from veritas.core.models.claims import Claim, ClaimKind
from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import Signature
from veritas.shared.errors import DomainValidationError
from veritas.shared.text import normalize_symbol_reference

__all__ = ["ClaimDraft", "build"]


@dataclass(frozen=True, slots=True)
class ClaimDraft:
    """What an extractor observed, before it is known to be a legal claim.

    Mirrors :class:`~veritas.core.models.Claim` field for field, minus
    ``confidence`` - which belongs to the rule that fired, not to the reading.
    """

    kind: ClaimKind
    subject: str
    location: SourceLocation
    raw_text: str
    asserted_value: str | None = None
    asserted_signature: Signature | None = None
    target: str | None = None


def build(
    draft: ClaimDraft, *, rule: str, confidence: float, evidence: Sequence[str] = ()
) -> ExtractedClaim | None:
    """Return the claim ``draft`` describes, or ``None`` if it is not well formed.

    ``None`` is an ordinary outcome, not an error: documentation is full of text
    that looks like an assertion until it is read closely. A false negative
    costs one stale sentence; a claim invented from an unreadable construct
    costs a reviewer's trust in every other finding.
    """
    if not normalize_symbol_reference(draft.subject):
        return None
    # A keyword is lexically an identifier and can never be a parameter name, so
    # a "parameter" called ``class`` is a misread table cell, not a parameter.
    if draft.target is not None and (
        not draft.target.isidentifier() or iskeyword(draft.target)
    ):
        return None
    try:
        claim = Claim(
            kind=draft.kind,
            subject=draft.subject,
            location=draft.location,
            raw_text=draft.raw_text,
            asserted_value=draft.asserted_value,
            asserted_signature=draft.asserted_signature,
            target=draft.target,
            confidence=confidence,
        )
    except DomainValidationError:
        # The kind requires a field the extractor could not observe, or the
        # quoted text was empty. Either way there is nothing defensible to say.
        return None
    return ExtractedClaim(
        claim=claim,
        provenance=ClaimProvenance(
            claim_identity=claim.identity,
            rule=rule,
            confidence=confidence,
            evidence=tuple(evidence),
        ),
    )
