"""Lifting docstrings out of Python source, with the lines they occupy."""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from veritas.adapters.parsing import PythonAdapter, PythonDocstringSource
from veritas.analysis.docs.sources import ExtractedDocument
from veritas.core.models import DocumentKind, SourceLocation
from veritas.shared.errors import ParseError

MODULE = '''"""The module.

It does things.
"""


class Client:
    """A client."""

    def fetch(self, url):
        """Fetch a URL.

        Args:
            url: The address.
        """

        def inner():
            """Nested."""
            return 1

        return inner()
'''

PATH = PurePosixPath("src/mypkg/client.py")


@pytest.fixture
def source():
    return PythonDocstringSource()


def found(source: PythonDocstringSource, text: str = MODULE) -> tuple[ExtractedDocument, ...]:
    return source.documents(PATH, text)


def test_every_docstring_becomes_a_document(source):
    assert len(found(source)) == 4


def test_documents_are_marked_as_docstrings(source):
    assert all(item.document.kind is DocumentKind.DOCSTRING for item in found(source))


def test_documents_are_returned_in_source_order(source):
    offsets = [item.document.line_offset for item in found(source)]
    assert offsets == sorted(offsets)


def test_the_first_line_is_the_line_the_quote_opens_on(source):
    module, *_ = found(source)
    assert module.document.first_line == 1
    assert module.document.lines[0] == "The module."


def test_a_location_inside_a_docstring_maps_onto_the_real_file(source):
    method = next(item for item in found(source) if "Fetch a URL." in item.document.content)
    assert method.document.locate(1).start_line == 11
    assert method.document.locate(4).start_line == 14


def test_indentation_is_removed_without_moving_any_line(source):
    method = next(item for item in found(source) if "Fetch a URL." in item.document.content)
    assert method.document.lines == ("Fetch a URL.", "", "Args:", "    url: The address.")
    assert method.document.locate(3).start_line == 13


def test_the_module_document_reports_the_span_the_module_symbol_has(source):
    module, *_ = found(source)
    assert module.owner == SourceLocation(path=PATH, start_line=1, end_line=21)


def test_owners_match_the_symbol_table_exactly(source):
    """Pairing is by span equality, so a drift here unbinds every docstring."""
    spans = {symbol.location for symbol in PythonAdapter().parse(PATH, MODULE)}
    owners = [item.owner for item in found(source)]
    assert sum(owner in spans for owner in owners) == 3


def test_a_nested_docstring_reports_a_span_no_symbol_claims(source):
    spans = {symbol.location for symbol in PythonAdapter().parse(PATH, MODULE)}
    nested = next(item for item in found(source) if item.document.content == "Nested.")
    assert nested.owner not in spans


def test_a_decorated_definition_is_owned_by_its_def_line(source):
    text = '@cache\ndef fetch():\n    """Fetch."""\n'
    (item,) = [entry for entry in found(source, text) if entry.document.content == "Fetch."]
    spans = {symbol.location for symbol in PythonAdapter().parse(PATH, text)}
    assert item.owner in spans


def test_a_file_with_no_docstrings_yields_none(source):
    assert found(source, "x = 1\n") == ()


def test_an_f_string_first_statement_is_not_a_docstring(source):
    """The same rule the indexer applies, because it is the same function."""
    assert found(source, 'def f():\n    f"not a docstring"\n') == ()


def test_a_single_line_docstring_keeps_its_text(source):
    (item,) = found(source, 'def f():\n    """Just this."""\n')
    assert item.document.content == "Just this."
    assert item.document.line_offset == 1


def test_a_syntax_error_is_a_per_file_failure(source):
    with pytest.raises(ParseError):
        source.documents(PATH, "def (")


def test_only_python_files_are_claimed(source):
    assert source.supports(PATH)
    assert not source.supports(PurePosixPath("README.md"))
    assert source.name == "python-docstring"
