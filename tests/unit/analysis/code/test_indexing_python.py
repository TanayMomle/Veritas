"""The two halves of the phase, joined: a real parser behind a real indexer.

Everything else tests one side of the seam with the other side faked. This test
exists because the interesting failures live in the join - a path that produces
one module name from two files, a syntax error that has to survive as a
diagnostic rather than as an exception, a symbol table that has to come out the
same twice.
"""

from __future__ import annotations

from tests.fakes import InMemorySourceProvider
from tests.parsing import FIXTURE_PATH, fixture_source
from veritas.adapters.parsing import PythonAdapter
from veritas.analysis.code import LanguageRegistry, SemanticDiffer, SymbolIndexer
from veritas.analysis.diagnostics import DiagnosticCode

BROKEN = "src/kitchen/broken.py"
DUPLICATE = "src/kitchen/duplicate.py"


def repository(extra: dict[str, str] | None = None) -> InMemorySourceProvider:
    """Return a provider holding the golden fixture and anything else supplied."""
    files = {
        FIXTURE_PATH: fixture_source("kitchen_sink.py"),
        "README.md": "# Not code\n",
        **(extra or {}),
    }
    after = {
        FIXTURE_PATH: fixture_source("kitchen_sink_after.py"),
        "README.md": "# Not code\n",
        **(extra or {}),
    }
    return InMemorySourceProvider({"base": files, "head": after})


def indexer() -> SymbolIndexer:
    return SymbolIndexer(registry=LanguageRegistry.of(PythonAdapter()))


class TestEndToEnd:
    def test_indexes_a_repository_through_the_real_parser(self):
        result = indexer().index(repository(), "base")
        assert result.stats.files_scanned == 1
        assert result.stats.symbols_indexed == len(result.table)
        assert "kitchen.sink.Client.fetch" in result.table

    def test_documentation_is_not_a_parse_target(self):
        result = indexer().index(repository(), "base")
        assert result.stats.files_skipped == 0
        assert result.diagnostics == ()

    def test_a_broken_file_degrades_only_itself(self):
        result = indexer().index(repository({BROKEN: "def broken(:\n"}), "base")
        assert result.stats.parse_failures == 1
        assert [item.code for item in result.diagnostics] == [DiagnosticCode.PARSE_FAILED]
        assert "kitchen.sink.Client.fetch" in result.table

    def test_two_files_claiming_one_module_name_are_reported(self):
        # ``src/kitchen/sink.py`` and ``kitchen/sink.py`` both reduce to
        # ``kitchen.sink``; every symbol in the second collides with the first.
        result = indexer().index(repository({"kitchen/sink.py": "TIMEOUT = 1\n"}), "base")
        codes = {item.code for item in result.diagnostics}
        assert codes == {DiagnosticCode.DUPLICATE_SYMBOL}
        assert result.table.get("kitchen.sink") is not None

    def test_a_property_and_its_setter_are_reported_rather_than_merged(self):
        source = (
            "class C:\n"
            "    @property\n"
            "    def host(self): ...\n"
            "    @host.setter\n"
            "    def host(self, value): ...\n"
        )
        result = indexer().index(repository({DUPLICATE: source}), "base")
        duplicates = [
            item for item in result.diagnostics if item.code is DiagnosticCode.DUPLICATE_SYMBOL
        ]
        assert [item.subject for item in duplicates] == ["kitchen.duplicate.C.host"]
        # The getter is the one documentation describes, and it is the one kept.
        getter = result.table.get("kitchen.duplicate.C.host")
        assert getter is not None
        assert getter.signature is not None
        assert getter.signature.names == ("self",)

    def test_the_same_revision_indexes_identically_twice(self):
        source = repository()
        assert indexer().index(source, "base").table == indexer().index(source, "base").table

    def test_diffing_two_indexed_revisions_reproduces_the_snapshot_shape(self):
        source = repository()
        base = indexer().index(source, "base").table
        head = indexer().index(source, "head").table
        changes = SemanticDiffer().diff(base, head)
        assert (changes.base_revision, changes.head_revision) == ("base", "head")
        assert changes.for_symbol("kitchen.sink.Client.fetch")


class TestPathologicalInput:
    def test_deep_nesting_does_not_exhaust_the_stack(self):
        # The walk is an explicit stack for exactly this reason: input is
        # untrusted, and a RecursionError escaping the engine is a crash rather
        # than a per-file degradation.
        depth = 400
        source = "".join(f"{' ' * (4 * level)}class C{level}:\n" for level in range(depth))
        source += f"{' ' * (4 * depth)}pass\n"
        result = indexer().index(repository({DUPLICATE: source}), "base")
        assert result.table.get(f"kitchen.duplicate.{'.'.join(f'C{n}' for n in range(depth))}")

    def test_a_file_of_many_symbols_is_indexed_whole(self):
        source = "".join(f"def f{index}(a, b=1):\n    return {index}\n\n" for index in range(500))
        result = indexer().index(repository({DUPLICATE: source}), "base")
        declared = [
            name for name in result.table.qualified_names if name.startswith("kitchen.duplicate.f")
        ]
        assert len(declared) == 500
