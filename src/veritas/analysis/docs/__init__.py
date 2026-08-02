"""Documentation intelligence: text becomes structured, evidence-ready claims.

The fourth stage of ``docs/architecture/overview.md``::

    SourceProvider + DocumentSource -> DocumentCollector -> DocumentBinding[]
    DocumentBinding + extractors    -> ClaimPipeline     -> ExtractionResult

Nothing here decides whether documentation is *true*. It decides what the
documentation *asserts*, records why it read it that way, and says so when a
construct was recognised and then declined. Verification is a separate stage
with a symbol table, and keeping the two apart is what lets extraction be
liberal about looking while staying conservative about claiming
(``docs/adr/0005-deterministic-claim-extraction.md``).

Two properties are enforced by tests rather than asserted here: the same
document always yields the same claims in the same order, and no claim exists
without a :class:`~veritas.analysis.docs.provenance.ClaimProvenance` explaining
it in terms a developer can check.
"""

from veritas.analysis.docs.claims import ClaimDraft
from veritas.analysis.docs.collector import CollectionResult, DocumentBinding, DocumentCollector
from veritas.analysis.docs.confidence import CERTAIN, CONFIDENCE_BANDS, MODERATE, STRONG
from veritas.analysis.docs.extractors import (
    DocstringExtractor,
    MarkdownCodeExtractor,
    MarkdownExtractor,
    MarkdownProseExtractor,
)
from veritas.analysis.docs.linker import ClaimLink, LinkStatus, SymbolLinker
from veritas.analysis.docs.pipeline import ClaimPipeline
from veritas.analysis.docs.provenance import (
    ClaimProvenance,
    ExtractedClaim,
    ExtractionOutput,
    ExtractionResult,
)
from veritas.analysis.docs.sources import DocumentSource, ExtractedDocument, MarkdownSource

__all__ = [
    "CERTAIN",
    "CONFIDENCE_BANDS",
    "MODERATE",
    "STRONG",
    "ClaimDraft",
    "ClaimLink",
    "ClaimPipeline",
    "ClaimProvenance",
    "CollectionResult",
    "DocstringExtractor",
    "DocumentBinding",
    "DocumentCollector",
    "DocumentSource",
    "ExtractedClaim",
    "ExtractedDocument",
    "ExtractionOutput",
    "ExtractionResult",
    "LinkStatus",
    "MarkdownCodeExtractor",
    "MarkdownExtractor",
    "MarkdownProseExtractor",
    "MarkdownSource",
    "SymbolLinker",
]
