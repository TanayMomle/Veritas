"""What the adapter declares a symbol to be, and what it walks into."""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from tests.parsing import parse
from veritas.adapters.parsing import PythonAdapter
from veritas.core.models import Symbol, SymbolKind
from veritas.shared.errors import ParseError


def names(source: str) -> list[str]:
    """Return every qualified name declared by ``source``, in declaration order."""
    return [symbol.qualified_name for symbol in parse(source)]


def declared(source: str, qualified_name: str) -> Symbol:
    """Return one symbol by qualified name."""
    found = {symbol.qualified_name: symbol for symbol in parse(source)}
    return found[qualified_name]


class TestAdapterContract:
    def test_declares_the_language_and_its_extension(self):
        adapter = PythonAdapter()
        assert adapter.language == "python"
        assert adapter.file_extensions == frozenset({".py"})

    def test_supports_matches_on_extension(self):
        adapter = PythonAdapter()
        assert adapter.supports(PurePosixPath("src/a.py"))
        assert not adapter.supports(PurePosixPath("README.md"))

    def test_stub_files_are_not_claimed(self):
        # ``client.pyi`` and ``client.py`` describe one module. Indexing both
        # would put two declarations of every symbol into the table.
        assert not PythonAdapter().supports(PurePosixPath("src/a.pyi"))

    def test_an_empty_file_still_declares_its_module(self):
        assert names("") == ["mypkg.client"]


class TestModuleSymbol:
    def test_spans_the_whole_file(self):
        symbol = declared("x = 1\ny = 2\n", "mypkg.client")
        assert symbol.kind is SymbolKind.MODULE
        assert (symbol.location.start_line, symbol.location.end_line) == (1, 2)

    def test_captures_the_module_docstring(self):
        assert declared('"""Module doc."""\n', "mypkg.client").docstring == "Module doc."

    def test_a_private_module_is_private(self):
        symbols = PythonAdapter().parse(PurePosixPath("src/mypkg/_internal.py"), "")
        assert not symbols[0].is_public


class TestClassesAndFunctions:
    def test_functions_at_module_level_are_functions(self):
        assert declared("def f(): ...", "mypkg.client.f").kind is SymbolKind.FUNCTION

    def test_functions_in_a_class_are_methods(self):
        source = "class C:\n    def f(self): ...\n"
        assert declared(source, "mypkg.client.C.f").kind is SymbolKind.METHOD

    def test_nested_classes_are_indexed_under_their_parent(self):
        source = "class Outer:\n    class Inner:\n        def f(self): ...\n"
        assert names(source) == [
            "mypkg.client",
            "mypkg.client.Outer",
            "mypkg.client.Outer.Inner",
            "mypkg.client.Outer.Inner.f",
        ]

    def test_declarations_are_returned_in_source_order(self):
        source = "class A:\n    def b(self): ...\n\ndef c(): ...\n"
        assert names(source) == [
            "mypkg.client",
            "mypkg.client.A",
            "mypkg.client.A.b",
            "mypkg.client.c",
        ]

    def test_function_bodies_are_not_indexed(self):
        # Internals are not interface. The body hash already records that they
        # changed, and a closure is not something documentation refers to.
        source = "def outer():\n    def inner(): ...\n    class Local: ...\n"
        assert names(source) == ["mypkg.client", "mypkg.client.outer"]

    def test_decorators_are_captured_as_written(self):
        source = "@lru_cache(maxsize=None)\n@staticmethod\ndef f(): ...\n"
        assert declared(source, "mypkg.client.f").decorators == (
            "@lru_cache(maxsize=None)",
            "@staticmethod",
        )

    def test_the_location_of_a_decorated_definition_starts_at_its_def(self):
        # Evidence should cite the declaration a reader is looking for, not the
        # decorator stack above it.
        source = "@decorator\ndef f(): ...\n"
        assert declared(source, "mypkg.client.f").location.start_line == 2

    def test_classes_carry_no_body_hash(self):
        # Hashing a class body would report every method edit twice.
        assert declared("class C:\n    def f(self): ...\n", "mypkg.client.C").body_hash is None

    def test_callables_carry_a_body_hash(self):
        assert declared("def f():\n    return 1\n", "mypkg.client.f").body_hash is not None


class TestConditionalDeclarations:
    def test_a_fallback_definition_is_indexed(self):
        # Missing it would report a documented symbol as absent when it is only
        # conditional - a false positive, the expensive kind of mistake.
        source = "try:\n    from _fast import encode\nexcept ImportError:\n    def encode(v): ...\n"
        assert "mypkg.client.encode" in names(source)

    def test_declarations_under_an_if_belong_to_the_enclosing_scope(self):
        source = "if sys.platform == 'win32':\n    TIMEOUT = 5\nelse:\n    OTHER = 6\n"
        assert names(source) == ["mypkg.client", "mypkg.client.TIMEOUT", "mypkg.client.OTHER"]

    def test_both_branches_of_a_conditional_definition_are_returned(self):
        # The adapter reports what is declared; resolving the collision, and
        # saying so, is the indexer's job.
        source = "if X:\n    def f(a): ...\nelse:\n    def f(b): ...\n"
        assert names(source).count("mypkg.client.f") == 2


class TestConstants:
    def test_module_level_assignment(self):
        symbol = declared("TIMEOUT = 30\n", "mypkg.client.TIMEOUT")
        assert (symbol.kind, symbol.value) == (SymbolKind.CONSTANT, "30")

    def test_class_level_assignment(self):
        source = "class C:\n    retries = 3\n"
        assert declared(source, "mypkg.client.C.retries").value == "3"

    def test_annotated_assignment_keeps_the_value(self):
        assert declared("TIMEOUT: int = 30\n", "mypkg.client.TIMEOUT").value == "30"

    def test_an_annotation_without_a_value_is_still_a_name(self):
        assert declared("DESCRIPTION: str\n", "mypkg.client.DESCRIPTION").value is None

    def test_values_are_stored_as_written(self):
        # Normalising the whitespace would corrupt the contents of a literal,
        # and evaluating it would mean running the repository under analysis.
        assert declared('SEPARATOR = "a  b"\n', "mypkg.client.SEPARATOR").value == '"a  b"'

    def test_tuple_unpacking_is_not_indexed(self):
        # Neither name is bound to something a reader could point at.
        assert names("A, B = 1, 2\n") == ["mypkg.client"]

    def test_attribute_targets_are_not_indexed(self):
        assert names("obj.attr = 1\n") == ["mypkg.client"]

    def test_assignments_inside_functions_are_not_indexed(self):
        assert names("def f():\n    LOCAL = 1\n") == ["mypkg.client", "mypkg.client.f"]


class TestPublicity:
    @pytest.mark.parametrize(
        ("source", "qualified_name", "expected"),
        [
            ("def f(): ...", "mypkg.client.f", True),
            ("def _f(): ...", "mypkg.client._f", False),
            ("class C:\n    def __init__(self): ...", "mypkg.client.C.__init__", True),
            ("class C:\n    def __mangled(self): ...", "mypkg.client.C.__mangled", False),
            ("class _C:\n    def f(self): ...", "mypkg.client._C.f", False),
            ("_X = 1", "mypkg.client._X", False),
        ],
    )
    def test_follows_the_underscore_convention_and_inherits_it(
        self, source, qualified_name, expected
    ):
        assert declared(source, qualified_name).is_public is expected


class TestDocstrings:
    def test_dedents_the_way_help_does(self):
        source = 'def f():\n    """Summary.\n\n    Detail.\n    """\n'
        assert declared(source, "mypkg.client.f").docstring == "Summary.\n\nDetail."

    def test_raw_docstrings_keep_their_escapes(self):
        source = 'def f():\n    r"""Matches \\d+."""\n'
        assert declared(source, "mypkg.client.f").docstring == "Matches \\d+."

    def test_an_fstring_is_not_a_docstring(self):
        # Python does not treat it as one either.
        source = 'def f(x):\n    f"not a docstring {x}"\n'
        assert declared(source, "mypkg.client.f").docstring is None

    def test_a_bytes_literal_is_not_a_docstring(self):
        source = 'def f():\n    b"payload"\n'
        assert declared(source, "mypkg.client.f").docstring is None

    def test_implicitly_concatenated_docstrings_are_joined(self):
        source = 'def f():\n    "one " "two"\n'
        assert declared(source, "mypkg.client.f").docstring == "one two"

    def test_no_docstring_is_none(self):
        assert declared("def f(): ...", "mypkg.client.f").docstring is None


class TestBodyHash:
    def hash_of(self, body: str) -> str | None:
        return declared(f"def f():\n{body}", "mypkg.client.f").body_hash

    def test_ignores_comments(self):
        assert self.hash_of("    return 1\n") == self.hash_of("    # why\n    return 1\n")

    def test_ignores_line_breaks_and_indentation(self):
        assert self.hash_of("    return [1, 2]\n") == self.hash_of(
            "    return [\n        1,\n        2\n    ]\n"
        )

    def test_a_trailing_comma_is_a_token_and_therefore_a_change(self):
        # A known limit, and the safe side of one: commas are not noise in
        # Python, where ``(1,)`` and ``(1)`` are different values. A reformat
        # that adds one reads as a body change rather than as nothing.
        assert self.hash_of("    return [1, 2]\n") != self.hash_of("    return [1, 2,]\n")

    def test_ignores_the_docstring(self):
        assert self.hash_of("    return 1\n") == self.hash_of('    """Doc."""\n    return 1\n')

    def test_changes_when_the_implementation_changes(self):
        assert self.hash_of("    return 1\n") != self.hash_of("    return 2\n")

    def test_is_stable_across_runs(self):
        assert self.hash_of("    return 1\n") == self.hash_of("    return 1\n")


class TestUnicodeAndFailures:
    def test_offsets_survive_non_ascii_characters(self):
        # Node offsets are byte offsets; slicing the decoded string instead
        # would silently truncate every name after a multi-byte character.
        source = 'GREETING = "héllo"\n\n\ndef after() -> None: ...\n'
        assert declared(source, "mypkg.client.GREETING").value == '"héllo"'
        assert declared(source, "mypkg.client.after").location.start_line == 4

    def test_a_syntax_error_fails_the_whole_file(self):
        with pytest.raises(ParseError):
            parse("def f(:\n")

    def test_parsing_is_deterministic(self):
        source = "class C:\n    def f(self, a=1): ...\n\nX = 2\n"
        assert parse(source) == parse(source)
