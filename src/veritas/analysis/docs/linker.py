"""Linking a claim's subject to the symbols it might be about.

Linking is *metadata*, not filtering. A claim whose subject resolves to nothing
is not deleted here - a documented symbol that no longer exists is the single
most valuable finding Veritas can produce, and dropping the claim would delete
the evidence for it. What linking produces is a picture of how much of the
documentation the symbol table can actually speak to, which is what turns "no
findings" into a statement with a denominator.

The resolution itself belongs to :meth:`~veritas.core.models.SymbolTable.resolve`
and is not reimplemented: a verification rule will resolve the same subject the
same way, and two implementations of "which symbol is this" is two answers.

Nothing here touches confidence. Whether a subject exists is evidence about the
code; confidence is a statement about reading the documentation, and mixing them
would let a verdict leak into extraction.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from veritas.analysis.docs.provenance import ClaimIdentity
from veritas.core.models.claims import Claim
from veritas.core.models.symbols import SymbolTable

__all__ = ["ClaimLink", "LinkStatus", "SymbolLinker"]


class LinkStatus(StrEnum):
    """How well a claim's subject matched the symbol table."""

    #: Exactly one symbol. The claim can be verified.
    RESOLVED = "resolved"
    #: Several symbols share the name. A verifier must abstain rather than pick.
    AMBIGUOUS = "ambiguous"
    #: Nothing matched. Either the symbol is gone, or it was never ours.
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class ClaimLink:
    """What one claim's subject resolved to.

    Attributes:
        claim_identity: The claim, identified independently of its line number.
        subject: The reference that was resolved.
        status: The outcome.
        candidates: Qualified names of every matching symbol, in table order.
    """

    claim_identity: ClaimIdentity
    subject: str
    status: LinkStatus
    candidates: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SymbolLinker:
    """Resolves claim subjects against one revision's symbol table."""

    symbols: SymbolTable

    def link(self, claims: Iterable[Claim]) -> tuple[ClaimLink, ...]:
        """Return one link per claim, in the order the claims arrived."""
        return tuple(self._link(claim) for claim in claims)

    def summary(self, links: Iterable[ClaimLink]) -> Mapping[LinkStatus, int]:
        """Return how many claims reached each outcome, zeroes included."""
        counts = dict.fromkeys(LinkStatus, 0)
        for link in links:
            counts[link.status] += 1
        return counts

    def _link(self, claim: Claim) -> ClaimLink:
        """Resolve one claim's subject."""
        candidates = self.symbols.resolve(claim.subject)
        if not candidates:
            status = LinkStatus.UNKNOWN
        elif len(candidates) == 1:
            status = LinkStatus.RESOLVED
        else:
            status = LinkStatus.AMBIGUOUS
        return ClaimLink(
            claim_identity=claim.identity,
            subject=claim.subject,
            status=status,
            candidates=tuple(symbol.qualified_name for symbol in candidates),
        )
