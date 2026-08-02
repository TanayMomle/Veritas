"""Collecting documents, and binding embedded ones to the code they describe."""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from tests.fakes import InMemorySourceProvider
from veritas.adapters.parsing import PythonAdapter, PythonDocstringSource
from veritas.analysis.code import LanguageRegistry, SymbolIndexer
from veritas.analysis.diagnostics import DiagnosticCode
from veritas.analysis.docs.collector import CollectionResult, DocumentCollector
from veritas.analysis.docs.sources import DocumentSource, ExtractedDocument, MarkdownSource
from veritas.core.models import Document, DocumentKind, SymbolTable
from veritas.shared.config import DEFAULT_MAX_FILE_BYTES
from veritas.shared.errors import ParseError, SourceUnavailableError

MODULE = '''"""The module."""


class Client:
    """The class."""

    def fetch(self):
        """The method."""

        def inner():
            """Nested, and attached to nothing that is indexed."""
'''


def symbols(files: dict[str, str]) -> SymbolTable:
    indexer = SymbolIndexer(LanguageRegistry.of(PythonAdapter()))
    return indexer.index(InMemorySourceProvider({"head": files}), "head").table


def collect(
    files: dict[str, str],
    *,
    sources: tuple[DocumentSource, ...] | None = None,
    symbol_table: SymbolTable | None = None,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> CollectionResult:
    collector = DocumentCollector(
        sources=sources if sources is not None else (MarkdownSource(), PythonDocstringSource()),
        max_file_bytes=max_file_bytes,
    )
    provider = InMemorySourceProvider({"head": files})
    return collector.collect(provider, "head", symbols=symbol_table)


def test_a_markdown_file_becomes_one_unbound_document():
    result = collect({"README.md": "# Title"})
    assert len(result.bindings) == 1
    assert result.bindings[0].symbol is None
    assert result.stats.documents_scanned == 1
    assert result.stats.files_scanned == 1


def test_files_no_source_claims_are_left_alone():
    result = collect({"Makefile": "all:", "image.png": "binary"})
    assert result.bindings == ()
    assert result.stats.files_scanned == 0


def test_docstrings_are_bound_to_the_declaration_they_hang_off():
    files = {"src/mypkg/client.py": MODULE}
    result = collect(files, symbol_table=symbols(files))
    bound = {
        binding.symbol.qualified_name
        for binding in result.bindings
        if binding.symbol is not None
    }
    assert bound == {"mypkg.client", "mypkg.client.Client", "mypkg.client.Client.fetch"}


def test_a_docstring_on_an_unindexed_declaration_is_reported_not_reattributed():
    """The nested function's docstring must not be blamed on the method."""
    files = {"src/mypkg/client.py": MODULE}
    result = collect(files, symbol_table=symbols(files))
    codes = [diagnostic.code for diagnostic in result.diagnostics]
    assert codes == [DiagnosticCode.CLAIM_SUBJECT_UNKNOWN]
    assert len(result.bindings) == 3


def test_without_a_symbol_table_no_docstring_can_be_attributed():
    result = collect({"src/mypkg/client.py": MODULE})
    assert result.bindings == ()
    assert len(result.diagnostics) == 4


def test_an_unparseable_module_is_a_per_file_failure():
    result = collect({"src/mypkg/broken.py": "def (", "README.md": "# Fine"})
    assert result.stats.parse_failures == 1
    assert len(result.bindings) == 1
    assert result.diagnostics[0].code is DiagnosticCode.PARSE_FAILED


def test_a_file_above_the_ceiling_is_skipped_and_named():
    result = collect({"README.md": "x" * 100}, max_file_bytes=10)
    assert result.stats.files_skipped == 1
    assert result.diagnostics[0].code is DiagnosticCode.FILE_TOO_LARGE
    assert "100 bytes" in result.diagnostics[0].message


def test_an_undecodable_file_is_skipped_and_named():
    collector = DocumentCollector.of(MarkdownSource())
    provider = InMemorySourceProvider(
        {"head": {"README.md": "# Title"}}, unreadable=frozenset({"README.md"})
    )
    result = collector.collect(provider, "head")
    assert result.diagnostics[0].code is DiagnosticCode.FILE_UNREADABLE
    assert result.stats.files_skipped == 1


def test_a_file_listed_but_absent_is_skipped_and_named():
    class Vanishing(InMemorySourceProvider):
        """Lists a file the revision does not actually contain."""

        def list_files(self, revision, prefixes=()):
            return (*super().list_files(revision, prefixes), PurePosixPath("gone.md"))

    collector = DocumentCollector.of(MarkdownSource())
    result = collector.collect(Vanishing({"head": {"README.md": "# Title"}}), "head")
    assert result.diagnostics[0].code is DiagnosticCode.FILE_MISSING
    assert len(result.bindings) == 1


def test_an_unlistable_revision_is_not_a_degraded_run():
    collector = DocumentCollector.of(MarkdownSource())
    with pytest.raises(SourceUnavailableError):
        collector.collect(InMemorySourceProvider({"head": {}}), "nope")


def test_bindings_are_ordered_deterministically():
    files = {"b.md": "# B", "a.md": "# A", "src/mypkg/client.py": MODULE}
    result = collect(files, symbol_table=symbols(files))
    paths = [str(binding.document.path) for binding in result.bindings]
    assert paths == sorted(paths)


def test_the_first_source_that_claims_a_path_reads_it():
    class Rival(DocumentSource):
        name = "rival"
        file_extensions = frozenset({".md"})

        def documents(self, path, source):
            del source
            return (
                ExtractedDocument(
                    document=Document(path=path, content="rival", kind=DocumentKind.PLAIN_TEXT)
                ),
            )

    result = collect({"README.md": "# Title"}, sources=(MarkdownSource(), Rival()))
    assert result.bindings[0].document.kind is DocumentKind.MARKDOWN


def test_a_source_that_raises_is_recorded_against_its_own_file():
    class Angry(DocumentSource):
        name = "angry"
        file_extensions = frozenset({".md"})

        def documents(self, path, source):
            del source
            raise ParseError("no", path=str(path), line=4)

    result = collect({"README.md": "# Title"}, sources=(Angry(),))
    location = result.diagnostics[0].location
    assert location is not None
    assert location.path == PurePosixPath("README.md")
    assert location.start_line == 4
    assert result.stats.parse_failures == 1


def test_an_empty_symbol_table_binds_nothing_but_still_collects_markdown():
    result = collect({"README.md": "# Title"}, symbol_table=SymbolTable.build([]))
    assert len(result.bindings) == 1
