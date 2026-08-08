"""Walking a revision for documentation, and binding it to the code it describes.

The mirror of :class:`~veritas.analysis.code.SymbolIndexer`, and built to the
same rule: every file it was asked about is either read or described. A file too
large, undecodable or unparseable produces a
:class:`~veritas.analysis.diagnostics.Diagnostic`, because a document that was
never scanned yields no claims, and no claims is indistinguishable from
documentation that is honest.

Embedded documents are paired with their symbol by **exact span equality**. A
docstring reports the declaration it hangs off; a symbol reports where it was
declared; the two match or they do not. Nothing is guessed from proximity, and
nothing is attributed to an enclosing scope - a docstring inside a nested
function belongs to a declaration Phase 1 does not index, so it pairs with
nothing and is reported rather than being blamed on the function around it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from types import MappingProxyType

from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode, oversized_reason
from veritas.analysis.docs.sources import DocumentSource, ExtractedDocument
from veritas.core.models.analysis import AnalysisStats
from veritas.core.models.documents import Document
from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import Symbol, SymbolTable
from veritas.core.ports.source import SourceProvider
from veritas.shared.config import DEFAULT_MAX_FILE_BYTES
from veritas.shared.errors import ParseError, SourceUnavailableError

__all__ = ["CollectionResult", "DocumentBinding", "DocumentCollector"]


@dataclass(frozen=True, slots=True)
class DocumentBinding:
    """A document, and the symbol it documents when there is one.

    Attributes:
        document: The text to extract claims from.
        symbol: The declaration this document is attached to. ``None`` for a
            standalone file, whose claims must name their own subjects.
    """

    document: Document
    symbol: Symbol | None = None


@dataclass(frozen=True, slots=True)
class CollectionResult:
    """Everything one documentation pass found, and everything it could not."""

    bindings: tuple[DocumentBinding, ...] = ()
    stats: AnalysisStats = field(default_factory=AnalysisStats)
    diagnostics: tuple[Diagnostic, ...] = ()


@dataclass(frozen=True, slots=True)
class DocumentCollector:
    """Reads a revision's documentation through a ``SourceProvider``.

    Attributes:
        sources: The document sources available to this run. The first one that
            claims a path reads it.
        max_file_bytes: Files larger than this are not read.
    """

    sources: tuple[DocumentSource, ...] = ()
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES

    @classmethod
    def of(cls, *sources: DocumentSource) -> DocumentCollector:
        """Return a collector over ``sources``."""
        return cls(sources=sources)

    def collect(
        self,
        provider: SourceProvider,
        revision: str,
        *,
        symbols: SymbolTable | None = None,
        prefixes: Sequence[str] = (),
    ) -> CollectionResult:
        """Return every document at ``revision``, bound to its symbol where one exists.

        Args:
            provider: Read-only access to the repository.
            revision: The revision to read.
            symbols: The symbol table for the same revision. Without it,
                embedded documents cannot be attributed and are skipped with a
                diagnostic rather than being extracted against no subject.
            prefixes: Optional path prefixes to restrict the listing to.

        Raises:
            SourceUnavailableError: If the revision itself cannot be listed.
        """
        accumulated = _Accumulation(owners=_index_owners(symbols))
        for path in sorted(provider.list_files(revision, prefixes), key=str):
            source = self._source_for(path)
            if source is not None:
                self._read(provider, source, path, revision, accumulated)
        return accumulated.result()

    def _source_for(self, path: PurePosixPath) -> DocumentSource | None:
        """Return the source that reads ``path``, or ``None``."""
        for source in self.sources:
            if source.supports(path):
                return source
        return None

    def _read(
        self,
        provider: SourceProvider,
        source: DocumentSource,
        path: PurePosixPath,
        revision: str,
        accumulated: _Accumulation,
    ) -> None:
        """Read one file, recording a diagnostic instead of raising."""
        refusal = oversized_reason(provider, path, revision, self.max_file_bytes)
        if refusal is not None:
            accumulated.skip(DiagnosticCode.FILE_TOO_LARGE, path, refusal)
            return

        try:
            text = provider.read_text(path, revision)
        except SourceUnavailableError as error:
            accumulated.skip(DiagnosticCode.FILE_UNREADABLE, path, error.message)
            return

        if text is None:
            accumulated.skip(
                DiagnosticCode.FILE_MISSING,
                path,
                "The file was listed at this revision but could not be read",
            )
            return

        size = len(text.encode("utf-8"))
        if size > self.max_file_bytes:
            accumulated.skip(
                DiagnosticCode.FILE_TOO_LARGE,
                path,
                f"The file is {size} bytes, above the {self.max_file_bytes} byte ceiling",
            )
            return

        try:
            found = source.documents(path, text)
        except ParseError as error:
            accumulated.fail(path, error)
            return

        accumulated.files_scanned += 1
        for extracted in found:
            accumulated.add(extracted)


def _index_owners(symbols: SymbolTable | None) -> Mapping[SourceLocation, Symbol]:
    """Return declarations indexed by the exact span they occupy.

    A span can be claimed twice - a route symbol shares its handler's lines - so
    the first symbol in qualified-name order wins and the rest are ignored. It
    only matters for documents, and a route carries its handler's docstring
    anyway, so the two answers are the same text.
    """
    if symbols is None:
        return MappingProxyType({})
    owners: dict[SourceLocation, Symbol] = {}
    for symbol in symbols:
        owners.setdefault(symbol.location, symbol)
    return MappingProxyType(owners)


@dataclass(slots=True)
class _Accumulation:
    """Mutable state of one collection pass."""

    owners: Mapping[SourceLocation, Symbol]
    bindings: list[DocumentBinding] = field(default_factory=list)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    files_scanned: int = 0
    files_skipped: int = 0
    parse_failures: int = 0

    def add(self, extracted: ExtractedDocument) -> None:
        """Bind one document to its symbol, or report that it has none."""
        if extracted.owner is None:
            self.bindings.append(DocumentBinding(document=extracted.document))
            return
        symbol = self.owners.get(extracted.owner)
        if symbol is None:
            self.diagnostics.append(
                Diagnostic(
                    code=DiagnosticCode.CLAIM_SUBJECT_UNKNOWN,
                    message=(
                        "Documentation is attached to a declaration that is not in the "
                        "symbol table; no claim can name a subject for it"
                    ),
                    location=extracted.document.locate(1),
                    subject=str(extracted.owner),
                )
            )
            return
        self.bindings.append(DocumentBinding(document=extracted.document, symbol=symbol))

    def skip(self, code: DiagnosticCode, path: PurePosixPath, message: str) -> None:
        """Record a file that was not read."""
        self.files_skipped += 1
        self.diagnostics.append(
            Diagnostic(
                code=code,
                message=message,
                location=SourceLocation.at(path, 1),
                subject=str(path),
            )
        )

    def fail(self, path: PurePosixPath, error: ParseError) -> None:
        """Record a file whose documents could not be lifted out."""
        self.parse_failures += 1
        line = error.context.get("line")
        self.diagnostics.append(
            Diagnostic(
                code=DiagnosticCode.PARSE_FAILED,
                message=error.message,
                location=SourceLocation.at(path, line if isinstance(line, int) else 1),
                subject=str(path),
            )
        )

    def result(self) -> CollectionResult:
        """Return the finished, deterministically ordered result."""
        ordered = sorted(
            self.bindings,
            key=lambda binding: (
                *binding.document.locate(1).sort_key,
                binding.document.line_offset,
            ),
        )
        return CollectionResult(
            bindings=tuple(ordered),
            stats=AnalysisStats(
                files_scanned=self.files_scanned,
                files_skipped=self.files_skipped,
                parse_failures=self.parse_failures,
                documents_scanned=len(ordered),
            ),
            diagnostics=tuple(sorted(self.diagnostics, key=lambda item: item.sort_key)),
        )
