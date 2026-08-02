"""The shape every Markdown extractor has.

:class:`~veritas.core.ports.ClaimExtractor` is the contract the domain declares:
a document goes in, claims come out. It is implemented here as written, so the
port stays a real boundary rather than an aspiration.

:meth:`MarkdownExtractor.read` is the richer answer the engine actually uses. It
carries the evidence behind each claim and the diagnostics for constructs that
were recognised and then declined - neither of which is a claim, and neither of
which the port should be widened to carry: a verification rule must be a pure
function of ``(claim, context)``, and giving it an extractor's reasoning to
consult is precisely what ADR 0001 rules out.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from veritas.analysis.docs.provenance import ExtractionOutput
from veritas.core.models.claims import Claim
from veritas.core.models.documents import Document, DocumentKind
from veritas.core.ports.extraction import ClaimExtractor

__all__ = ["MarkdownExtractor"]


class MarkdownExtractor(ClaimExtractor, ABC):
    """A claim extractor for Markdown that also reports why it claimed."""

    @property
    def supported_kinds(self) -> frozenset[DocumentKind]:
        return frozenset({DocumentKind.MARKDOWN})

    @abstractmethod
    def read(self, document: Document) -> ExtractionOutput:
        """Return the claims in ``document``, each with its evidence."""

    def extract(self, document: Document) -> tuple[Claim, ...]:
        """Return every claim found in ``document``."""
        return tuple(item.claim for item in self.read(document).claims)
