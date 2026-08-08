"""Building one revision's :class:`~veritas.core.models.SymbolTable`.

The indexer is the only place that turns a repository into an oracle, and it is
built to be *total*: every file it was asked about ends up either indexed or
described. A file that is too large, undecodable, unparseable, or that declares
a name another file already claimed, produces a
:class:`~veritas.analysis.diagnostics.Diagnostic`. Silently dropping any of them
would leave the run reporting zero findings for that file, which is
indistinguishable from documentation that is honest.

Failures are per file, never per run. One unparseable module degrades that
module's coverage and nothing else - which is also what keeps a repository
containing a single generated monstrosity analysable at all.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from veritas.analysis.code.registry import LanguageRegistry
from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode, oversized_reason
from veritas.core.models.analysis import AnalysisStats
from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import Symbol, SymbolTable
from veritas.core.ports.language import LanguageAdapter
from veritas.core.ports.source import SourceProvider
from veritas.shared.config import DEFAULT_MAX_FILE_BYTES
from veritas.shared.errors import ParseError, SourceUnavailableError

__all__ = ["IndexResult", "SymbolIndexer"]


@dataclass(frozen=True, slots=True)
class IndexResult:
    """One revision, indexed.

    Attributes:
        table: The symbols that were successfully indexed.
        stats: How much was scanned, skipped and failed.
        diagnostics: What was not indexed, and why. Ordered deterministically.
    """

    table: SymbolTable
    stats: AnalysisStats = field(default_factory=AnalysisStats)
    diagnostics: tuple[Diagnostic, ...] = ()


@dataclass(frozen=True, slots=True)
class SymbolIndexer:
    """Reads a revision through a :class:`~veritas.core.ports.SourceProvider`.

    Attributes:
        registry: The language adapters available to this run.
        max_file_bytes: Files larger than this are not read. Generated code and
            vendored bundles are the common case, and they poison both the
            symbol table and the time budget.
    """

    registry: LanguageRegistry
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES

    def index(
        self, provider: SourceProvider, revision: str, *, prefixes: Sequence[str] = ()
    ) -> IndexResult:
        """Return the symbol table for ``revision``.

        Args:
            provider: Read-only access to the repository.
            revision: The revision to index.
            prefixes: Optional path prefixes to restrict the listing to.

        Raises:
            SourceUnavailableError: If the revision itself cannot be listed.
                A revision that cannot be enumerated is not a degraded run, it
                is no run at all.
        """
        accumulated = _Accumulation()
        for path in sorted(provider.list_files(revision, prefixes), key=str):
            adapter = self.registry.adapter_for(path)
            if adapter is not None:
                self._index_file(provider, adapter, path, revision, accumulated)
        return accumulated.result(revision)

    def _index_file(
        self,
        provider: SourceProvider,
        adapter: LanguageAdapter,
        path: PurePosixPath,
        revision: str,
        accumulated: _Accumulation,
    ) -> None:
        """Index one file, recording a diagnostic instead of raising."""
        refusal = oversized_reason(provider, path, revision, self.max_file_bytes)
        if refusal is not None:
            accumulated.skip(DiagnosticCode.FILE_TOO_LARGE, path, refusal)
            return

        try:
            source = provider.read_text(path, revision)
        except SourceUnavailableError as error:
            accumulated.skip(DiagnosticCode.FILE_UNREADABLE, path, error.message)
            return

        if source is None:
            accumulated.skip(
                DiagnosticCode.FILE_MISSING,
                path,
                "The file was listed at this revision but could not be read",
            )
            return

        size = len(source.encode("utf-8"))
        if size > self.max_file_bytes:
            accumulated.skip(
                DiagnosticCode.FILE_TOO_LARGE,
                path,
                f"The file is {size} bytes, above the {self.max_file_bytes} byte ceiling",
            )
            return

        try:
            symbols = adapter.parse(path, source)
        except ParseError as error:
            accumulated.fail(path, error)
            return

        accumulated.files_scanned += 1
        for symbol in symbols:
            accumulated.add(symbol)


@dataclass(slots=True)
class _Accumulation:
    """Mutable state of one indexing pass.

    Kept separate from :class:`SymbolIndexer` so the indexer itself stays
    immutable and reusable across revisions - the same instance indexes base and
    head, and neither run can see the other.
    """

    symbols: dict[str, Symbol] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    files_scanned: int = 0
    files_skipped: int = 0
    parse_failures: int = 0

    def add(self, symbol: Symbol) -> None:
        """Index ``symbol``, or report that its name is already taken.

        The first declaration in path-then-source order wins. Which one wins
        matters less than that the loser is named: two declarations competing
        for one qualified name means every claim about that name is being
        verified against one of them arbitrarily, and a reader has to be told.
        """
        existing = self.symbols.get(symbol.qualified_name)
        if existing is None:
            self.symbols[symbol.qualified_name] = symbol
            return
        self.diagnostics.append(
            Diagnostic(
                code=DiagnosticCode.DUPLICATE_SYMBOL,
                message=(
                    f"{symbol.qualified_name} is already declared at {existing.location}; "
                    f"this declaration was not indexed"
                ),
                location=symbol.location,
                subject=symbol.qualified_name,
            )
        )

    def skip(self, code: DiagnosticCode, path: PurePosixPath, message: str) -> None:
        """Record a file that was not parsed."""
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
        """Record a file that could not be parsed."""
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

    def result(self, revision: str) -> IndexResult:
        """Return the finished, deterministically ordered result."""
        return IndexResult(
            table=SymbolTable.build(list(self.symbols.values()), revision=revision),
            stats=AnalysisStats(
                files_scanned=self.files_scanned,
                files_skipped=self.files_skipped,
                parse_failures=self.parse_failures,
                symbols_indexed=len(self.symbols),
            ),
            diagnostics=tuple(sorted(self.diagnostics, key=lambda item: item.sort_key)),
        )
