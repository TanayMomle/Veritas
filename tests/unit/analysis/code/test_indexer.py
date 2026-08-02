"""Indexing is total: everything is either in the table or in a diagnostic."""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from tests.factories import make_symbol
from tests.fakes import InMemorySourceProvider, StaticLanguageAdapter
from veritas.analysis.code import IndexResult, LanguageRegistry, SymbolIndexer
from veritas.analysis.diagnostics import DiagnosticCode
from veritas.core.models import SymbolKind
from veritas.shared.errors import SourceUnavailableError

CLIENT = "src/mypkg/client.py"
SERVER = "src/mypkg/server.py"


def indexer(adapter: StaticLanguageAdapter, **kwargs) -> SymbolIndexer:
    return SymbolIndexer(registry=LanguageRegistry.of(adapter), **kwargs)


def provider(files: dict[str, str], **kwargs) -> InMemorySourceProvider:
    return InMemorySourceProvider({"head": files}, **kwargs)


class TestHappyPath:
    def test_indexes_the_symbols_an_adapter_returns(self):
        adapter = StaticLanguageAdapter({CLIENT: [make_symbol("mypkg.client.Client")]})
        result = indexer(adapter).index(provider({CLIENT: "source"}), "head")
        assert result.table.qualified_names == frozenset({"mypkg.client.Client"})

    def test_records_the_revision_on_the_table(self):
        result = indexer(StaticLanguageAdapter()).index(provider({CLIENT: ""}), "head")
        assert result.table.revision == "head"

    def test_counts_what_it_scanned(self):
        adapter = StaticLanguageAdapter(
            {CLIENT: [make_symbol("a.b")], SERVER: [make_symbol("c.d")]}
        )
        result = indexer(adapter).index(provider({CLIENT: "", SERVER: ""}), "head")
        assert (result.stats.files_scanned, result.stats.symbols_indexed) == (2, 2)

    def test_ignores_files_no_adapter_claims(self):
        # A README is not a parse target; it is phase 2's input, not a skip.
        result = indexer(StaticLanguageAdapter()).index(provider({"README.md": ""}), "head")
        assert (result.stats.files_scanned, result.stats.files_skipped) == (0, 0)
        assert result.diagnostics == ()

    def test_passes_prefixes_through_to_the_provider(self):
        adapter = StaticLanguageAdapter({CLIENT: [make_symbol("a.b")]})
        source = provider({CLIENT: "", "other/thing.py": ""})
        result = indexer(adapter).index(source, "head", prefixes=("src/",))
        assert result.stats.files_scanned == 1

    def test_an_unlistable_revision_is_not_a_degraded_run(self):
        with pytest.raises(SourceUnavailableError):
            indexer(StaticLanguageAdapter()).index(provider({}), "nonexistent")


class TestDiagnostics:
    def test_a_file_that_cannot_be_read_is_reported(self):
        source = provider({CLIENT: "x"}, unreadable=frozenset({CLIENT}))
        result = indexer(StaticLanguageAdapter()).index(source, "head")
        assert [item.code for item in result.diagnostics] == [DiagnosticCode.FILE_UNREADABLE]
        assert result.stats.files_skipped == 1

    def test_a_file_that_vanished_between_listing_and_reading_is_reported(self):
        class Vanishing(InMemorySourceProvider):
            def read_text(self, path: PurePosixPath, revision: str) -> str | None:
                del path, revision
                return None

        result = indexer(StaticLanguageAdapter()).index(Vanishing({"head": {CLIENT: "x"}}), "head")
        assert [item.code for item in result.diagnostics] == [DiagnosticCode.FILE_MISSING]

    def test_a_file_above_the_size_ceiling_is_reported(self):
        result = indexer(StaticLanguageAdapter(), max_file_bytes=8).index(
            provider({CLIENT: "x" * 100}), "head"
        )
        assert [item.code for item in result.diagnostics] == [DiagnosticCode.FILE_TOO_LARGE]
        assert result.stats.files_skipped == 1

    def test_the_ceiling_is_measured_in_bytes_not_characters(self):
        # Four characters, eight bytes.
        result = indexer(StaticLanguageAdapter(), max_file_bytes=4).index(
            provider({CLIENT: "é" * 4}), "head"
        )
        assert [item.code for item in result.diagnostics] == [DiagnosticCode.FILE_TOO_LARGE]

    def test_a_parse_failure_is_counted_and_cited(self):
        adapter = StaticLanguageAdapter(failing=frozenset({CLIENT}))
        result = indexer(adapter).index(provider({CLIENT: "x"}), "head")
        assert result.stats.parse_failures == 1
        assert result.diagnostics[0].code is DiagnosticCode.PARSE_FAILED
        assert result.diagnostics[0].location is not None
        assert result.diagnostics[0].location.start_line == 7

    def test_one_unparseable_file_does_not_stop_the_run(self):
        adapter = StaticLanguageAdapter(
            {SERVER: [make_symbol("mypkg.server.serve")]}, failing=frozenset({CLIENT})
        )
        result = indexer(adapter).index(provider({CLIENT: "x", SERVER: "y"}), "head")
        assert result.table.qualified_names == frozenset({"mypkg.server.serve"})
        assert (result.stats.files_scanned, result.stats.parse_failures) == (1, 1)

    def test_diagnostics_are_ordered_deterministically(self):
        adapter = StaticLanguageAdapter(failing=frozenset({CLIENT, SERVER}))
        result = indexer(adapter).index(provider({SERVER: "y", CLIENT: "x"}), "head")
        assert [item.subject for item in result.diagnostics] == [CLIENT, SERVER]


class TestDuplicateSymbols:
    def duplicated(self) -> IndexResult:
        first = make_symbol("mypkg.client.Client", line=10)
        second = make_symbol("mypkg.client.Client", line=40)
        adapter = StaticLanguageAdapter({CLIENT: [first, second]})
        return indexer(adapter).index(provider({CLIENT: "x"}), "head")

    def test_the_first_declaration_wins(self):
        indexed = self.duplicated().table.get("mypkg.client.Client")
        assert indexed is not None
        assert indexed.location.start_line == 10

    def test_the_loser_is_never_discarded_in_silence(self):
        # Two declarations competing for one name means every claim about that
        # name is being checked against one of them arbitrarily.
        diagnostics = self.duplicated().diagnostics
        assert [item.code for item in diagnostics] == [DiagnosticCode.DUPLICATE_SYMBOL]
        assert diagnostics[0].subject == "mypkg.client.Client"

    def test_the_diagnostic_cites_both_declarations(self):
        diagnostic = self.duplicated().diagnostics[0]
        assert diagnostic.location is not None
        assert diagnostic.location.start_line == 40
        assert "10" in diagnostic.message

    def test_the_table_is_still_built(self):
        result = self.duplicated()
        assert result.stats.symbols_indexed == 1

    def test_names_colliding_across_files_are_reported_too(self):
        adapter = StaticLanguageAdapter(
            {
                CLIENT: [make_symbol("mypkg.thing", path=CLIENT)],
                SERVER: [make_symbol("mypkg.thing", path=SERVER)],
            }
        )
        result = indexer(adapter).index(provider({CLIENT: "x", SERVER: "y"}), "head")
        assert [item.code for item in result.diagnostics] == [DiagnosticCode.DUPLICATE_SYMBOL]
        # Path order decides, so the outcome does not depend on listing order.
        indexed = result.table.get("mypkg.thing")
        assert indexed is not None
        assert str(indexed.location.path) == CLIENT


class TestReuse:
    def test_one_indexer_indexes_two_revisions_independently(self):
        adapter = StaticLanguageAdapter(
            {CLIENT: [make_symbol("mypkg.client.Client", kind=SymbolKind.CLASS)]}
        )
        shared = SymbolIndexer(registry=LanguageRegistry.of(adapter))
        source = InMemorySourceProvider({"base": {CLIENT: "a"}, "head": {CLIENT: "b"}})
        base = shared.index(source, "base")
        head = shared.index(source, "head")
        assert base.table.symbols == head.table.symbols
        assert (base.table.revision, head.table.revision) == ("base", "head")
