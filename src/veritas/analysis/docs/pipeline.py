"""Documentation in, claims out - the whole of stage four in one object.

The pipeline owns composition and nothing else: it collects documents, offers
each to every extractor that can read it, and folds the results into one
:class:`~veritas.analysis.docs.provenance.ExtractionResult`. All the judgement
lives in the extractors, which is what keeps the interesting decisions in
modules that can be tested against a single construct.

Extractors are injected rather than discovered, exactly as language adapters are
in :class:`~veritas.analysis.code.SymbolIndexer`. A composition root decides
which rules are in play; the pipeline never imports one it was not given, so a
test can run a single rule over a single document.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from veritas.analysis.diagnostics import Diagnostic
from veritas.analysis.docs.collector import DocumentBinding, DocumentCollector
from veritas.analysis.docs.extractors.base import MarkdownExtractor
from veritas.analysis.docs.extractors.docstrings import DocstringExtractor
from veritas.analysis.docs.provenance import ExtractionOutput, ExtractionResult
from veritas.core.models.analysis import AnalysisStats
from veritas.core.models.symbols import SymbolTable
from veritas.core.ports.source import SourceProvider

__all__ = ["ClaimPipeline"]


@dataclass(frozen=True, slots=True)
class ClaimPipeline:
    """Turns a revision's documentation into claims.

    Attributes:
        collector: Finds the documents and binds embedded ones to their symbols.
        extractors: Extractors that read a document on its own.
        docstrings: The extractor for documentation bound to a declaration, or
            ``None`` to leave docstrings unread.
    """

    collector: DocumentCollector
    extractors: tuple[MarkdownExtractor, ...] = ()
    docstrings: DocstringExtractor | None = None

    def run(
        self,
        provider: SourceProvider,
        revision: str,
        *,
        symbols: SymbolTable | None = None,
        prefixes: Sequence[str] = (),
    ) -> ExtractionResult:
        """Return every claim the documentation at ``revision`` makes.

        Args:
            provider: Read-only access to the repository.
            revision: The revision to read.
            symbols: The symbol table for the same revision, needed to attribute
                embedded documentation.
            prefixes: Optional path prefixes to restrict the listing to.

        Raises:
            SourceUnavailableError: If the revision itself cannot be listed.
        """
        collected = self.collector.collect(
            provider, revision, symbols=symbols, prefixes=prefixes
        )
        return self._extract(
            collected.bindings, stats=collected.stats, diagnostics=collected.diagnostics
        )

    def extract(self, bindings: Sequence[DocumentBinding]) -> ExtractionResult:
        """Return the claims in already-collected documents.

        The seam a test uses: no provider, no revision, no repository.
        """
        return self._extract(
            bindings,
            stats=AnalysisStats(documents_scanned=len(bindings)),
            diagnostics=(),
        )

    def _extract(
        self,
        bindings: Sequence[DocumentBinding],
        *,
        stats: AnalysisStats,
        diagnostics: Sequence[Diagnostic],
    ) -> ExtractionResult:
        """Run every applicable extractor over every binding."""
        outputs: list[ExtractionOutput] = []
        for binding in bindings:
            outputs.extend(
                extractor.read(binding.document)
                for extractor in self.extractors
                if extractor.supports(binding.document)
            )
            if self.docstrings is not None and self.docstrings.supports(binding):
                outputs.append(self.docstrings.read(binding))
        return ExtractionResult.build(outputs, stats=stats, diagnostics=diagnostics)
