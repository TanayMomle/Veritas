"""Port: drafting the corrected documentation.

The generator is invoked *after* a verdict exists and never participates in
reaching one. It receives a finding that already cites the code contradicting
the documentation, and its only job is to write the replacement prose.

This ordering is the reason an LLM can be used here at all. A model that decides
whether documentation is wrong produces unfalsifiable claims; a model that
rewrites a sentence to match a signature already proven by the AST produces a
diff a reviewer can check in seconds.

Implementations must return ``None`` rather than guess when the fix is not
obvious, and must never widen the edit beyond the finding's own location.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from veritas.core.models.documents import Document
from veritas.core.models.findings import Finding, SuggestedFix

__all__ = ["FixGenerator"]


class FixGenerator(ABC):
    """Proposes a documentation rewrite for an already-verified finding."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Stable identifier of the generator, recorded on each report."""

    @abstractmethod
    def generate(self, finding: Finding, document: Document) -> SuggestedFix | None:
        """Return a proposed rewrite, or ``None`` if none can be made safely.

        Args:
            finding: The verified problem. Its evidence states what the code
                actually does and is the only permitted basis for the rewrite.
            document: The documentation containing the claim, for surrounding
                context such as heading level and prose style.

        Raises:
            IntegrationError: If an external provider fails. Callers must treat
                remediation as best-effort: losing a suggested fix degrades the
                report, it does not invalidate the verdict.
        """
