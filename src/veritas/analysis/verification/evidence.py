"""Building the citation a verdict rests on.

:class:`~veritas.core.models.findings.Evidence` is what makes a finding
defensible rather than merely confident: a summary, a file and a line a reviewer
can open, and - where a comparison was made - both sides of it. ``Finding``
already refuses to be constructed as ``VERIFIED_BROKEN`` without one.

Every summary here is rendered from :data:`EVIDENCE_TEMPLATES` for the same
reason every explanation is rendered from a template in
:mod:`~veritas.analysis.verification.reasons`: a rule that formats its own
citation can cite anything. The operands come from the domain objects
themselves - :meth:`Symbol.render` and :meth:`SemanticChange.describe` - so the
text in a finding is the text the earlier stages already committed to.

Four shapes of citation exist, and they are the four ways code can speak to a
claim: a declaration that answers it, a declaration that has gone, a recorded
change that explains the difference, and one of several declarations that made
the reference ambiguous.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from veritas.core.models.changes import SemanticChange
from veritas.core.models.findings import Evidence
from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import Symbol

__all__ = [
    "EVIDENCE_TEMPLATES",
    "EvidenceKind",
    "absence",
    "candidate",
    "declaration",
    "from_change",
]


class EvidenceKind(StrEnum):
    """What a citation shows."""

    #: The declaration the claim is about, as it stands at head.
    DECLARATION = "declaration"
    #: Where the declaration stood at base, and the fact that it no longer does.
    ABSENCE = "absence"
    #: A classified difference between the two revisions.
    CHANGE = "change"
    #: One of several declarations a reference matched.
    CANDIDATE = "candidate"


EVIDENCE_TEMPLATES: Final[Mapping[EvidenceKind, str]] = MappingProxyType(
    {
        EvidenceKind.DECLARATION: "declared as {rendered}",
        EvidenceKind.ABSENCE: "declared as {rendered} at the base revision, and nowhere at head",
        EvidenceKind.CHANGE: "{described}",
        EvidenceKind.CANDIDATE: "one of several declarations matched: {rendered}",
    }
)


def declaration(
    symbol: Symbol, *, documented: str | None = None, actual: str | None = None
) -> Evidence:
    """Cite the declaration a claim was checked against.

    Args:
        symbol: The declaration that was read.
        documented: What the documentation asserted, when a value was compared.
        actual: What the code declares, when a value was compared.
    """
    return Evidence(
        summary=EVIDENCE_TEMPLATES[EvidenceKind.DECLARATION].format(rendered=symbol.render()),
        location=symbol.location,
        expected=documented,
        actual=actual,
    )


def absence(symbol: Symbol, *, documented: str | None = None) -> Evidence:
    """Cite a declaration that existed at base and does not exist at head.

    The location is the *base* declaration, which is the only place a reader can
    be sent: there is nothing at head to point at, and that is the finding.
    """
    return Evidence(
        summary=EVIDENCE_TEMPLATES[EvidenceKind.ABSENCE].format(rendered=symbol.render()),
        location=symbol.location,
        expected=documented,
        actual=None,
    )


def from_change(change: SemanticChange, *, location: SourceLocation) -> Evidence:
    """Cite a recorded semantic change.

    Args:
        change: The change to cite. Its own description is used verbatim, so the
            wording of a ``because:`` line is fixed by the diff layer rather
            than by whichever rule happened to match on it.
        location: Where to send the reader when the change carries no location
            of its own.
    """
    return Evidence(
        summary=EVIDENCE_TEMPLATES[EvidenceKind.CHANGE].format(described=change.describe()),
        location=change.location if change.location is not None else location,
        expected=change.before,
        actual=change.after,
    )


def candidate(symbol: Symbol) -> Evidence:
    """Cite one of the declarations that made a reference ambiguous.

    An abstention is worth more when it says what it was torn between, and every
    candidate is a real line a reader can open and disambiguate.
    """
    return Evidence(
        summary=EVIDENCE_TEMPLATES[EvidenceKind.CANDIDATE].format(rendered=symbol.render()),
        location=symbol.location,
    )
