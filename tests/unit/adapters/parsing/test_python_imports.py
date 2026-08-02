"""The import table: what a module borrowed, and from where."""

from __future__ import annotations

from pathlib import PurePosixPath

from veritas.adapters.parsing import collect_imports
from veritas.adapters.parsing.treesitter import parse_source, python_parser


def imports(source: str) -> dict[str, str]:
    """Return the bindings ``source`` introduces."""
    parsed = parse_source(python_parser(), source, path=PurePosixPath("src/mypkg/client.py"))
    return dict(collect_imports(parsed.root, parsed.data))


class TestPlainImports:
    def test_a_dotted_import_maps_to_itself(self):
        # The reference a document would write is already the full path.
        assert imports("import os.path\n") == {"os.path": "os.path"}

    def test_an_alias_maps_to_its_origin(self):
        assert imports("import json as j\n") == {"j": "json"}

    def test_several_names_in_one_statement(self):
        assert imports("import os, sys\n") == {"os": "os", "sys": "sys"}


class TestFromImports:
    def test_binds_the_imported_name_to_its_full_path(self):
        assert imports("from a.b import c\n") == {"c": "a.b.c"}

    def test_aliases_are_resolved(self):
        assert imports("from a.b import c as d\n") == {"d": "a.b.c"}

    def test_several_names_in_one_statement(self):
        assert imports("from a import b, c as d\n") == {"b": "a.b", "d": "a.c"}

    def test_relative_imports_keep_their_dots(self):
        assert imports("from . import sibling\n") == {"sibling": ".sibling"}

    def test_relative_package_imports(self):
        assert imports("from .pkg import thing\n") == {"thing": ".pkg.thing"}

    def test_parent_relative_imports(self):
        assert imports("from ..pkg import thing\n") == {"thing": "..pkg.thing"}


class TestWhatIsNotRecorded:
    def test_star_imports_bind_nothing_this_module_can_know(self):
        assert imports("from a import *\n") == {}

    def test_future_imports_bind_no_symbol(self):
        assert imports("from __future__ import annotations\n") == {}


class TestScopeAndPrecedence:
    def test_function_local_imports_are_collected(self):
        # They bind a real name, and a documented example may use it.
        assert imports("def f():\n    import json\n") == {"json": "json"}

    def test_the_first_binding_wins(self):
        # The shape that produces duplicates is a deliberate fallback, and the
        # first branch is the one that matters.
        source = (
            "try:\n"
            "    from _fast import encode\n"
            "except ImportError:\n"
            "    from _pure import encode\n"
        )
        assert imports(source) == {"encode": "_fast.encode"}

    def test_bindings_are_returned_in_source_order(self):
        assert list(imports("import b\nimport a\n")) == ["b", "a"]

    def test_a_module_with_no_imports_has_no_bindings(self):
        assert imports("x = 1\n") == {}
