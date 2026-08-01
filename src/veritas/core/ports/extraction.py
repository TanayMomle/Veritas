"""Port: turning documentation into claims.

Extractors read documentation and emit the assertions it makes. They are the
only component permitted to interpret prose, and they answer exactly one
question: *what does this text assert?* They never answer *is it true?* - that
belongs to :mod:`veritas.core.ports.verification`, which has the symbol table.

Keeping the two apart is what allows extraction to be liberal (guess at
structure, attach a confidence) while verification stays conservative (refuse to
report unless certain).
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from veritas.core.models.claims import Claim
from veritas.core.models.documents import Document, DocumentKind

__all__ = ["ClaimExtractor"]


class ClaimExtractor(ABC):
    """Extracts claims of one shape from documentation."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Stable identifier used in logs and coverage statistics."""

    @property
    @abstractmethod
    def supported_kinds(self) -> frozenset[DocumentKind]:
        """Document syntaxes this extractor understands."""

    @abstractmethod
    def extract(self, document: Document) -> tuple[Claim, ...]:
        """Return every claim found in ``document``.

        Locations must be file-anchored - build them with
        :meth:`~veritas.core.models.documents.Document.locate` so embedded
        documentation resolves to real lines in the containing file.

        Raises:
            DocumentExtractionError: If the document is malformed beyond
                recovery. Prefer returning fewer claims over raising: a partially
                readable document should still yield the claims that were legible.
        """

    def supports(self, document: Document) -> bool:
        """Return whether this extractor can read ``document``."""
        return document.kind in self.supported_kinds
