"""Documents map extracted text back onto real file lines."""

from __future__ import annotations

import pytest

from veritas.core.models import Document, DocumentKind, SourceLocation
from veritas.shared.errors import DomainValidationError

MARKDOWN = "# Title\n\nCall `fetch(url)`.\nIt returns a Response.\n"


class TestStandaloneDocument:
    def test_lines_exclude_terminators(self):
        document = Document.create("README.md", MARKDOWN)
        assert document.lines[2] == "Call `fetch(url)`."
        assert document.first_line == 1
        assert document.last_line == 4

    def test_locate_is_identity_without_an_offset(self):
        document = Document.create("README.md", MARKDOWN)
        assert str(document.locate(3)) == "README.md:3"
        assert str(document.locate(3, 4)) == "README.md:3-4"

    def test_excerpt_returns_the_quoted_text(self):
        document = Document.create("README.md", MARKDOWN)
        assert document.excerpt(document.locate(3)) == "Call `fetch(url)`."
        assert document.excerpt(document.locate(3, 4)) == (
            "Call `fetch(url)`.\nIt returns a Response."
        )

    def test_empty_document_is_valid(self):
        document = Document.create("README.md", "")
        assert document.lines == ()
        assert document.last_line == 1


class TestEmbeddedDocument:
    def test_locate_maps_onto_the_containing_file(self):
        # A docstring whose first line is line 101 of src/client.py.
        docstring = Document.create(
            "src/client.py",
            "Fetch a document.\n\nThe timeout is 30 seconds.",
            DocumentKind.DOCSTRING,
            line_offset=100,
        )
        assert str(docstring.locate(3)) == "src/client.py:103"
        assert docstring.first_line == 101
        assert docstring.last_line == 103

    def test_excerpt_round_trips_through_the_offset(self):
        docstring = Document.create(
            "src/client.py",
            "Fetch a document.\n\nThe timeout is 30 seconds.",
            DocumentKind.DOCSTRING,
            line_offset=100,
        )
        assert docstring.excerpt(docstring.locate(3)) == "The timeout is 30 seconds."

    def test_rejects_a_negative_offset(self):
        with pytest.raises(DomainValidationError):
            Document.create("src/client.py", "x", DocumentKind.DOCSTRING, line_offset=-1)


class TestExcerptGuards:
    def test_rejects_a_location_in_another_file(self):
        document = Document.create("README.md", MARKDOWN)
        with pytest.raises(DomainValidationError):
            document.excerpt(SourceLocation.at("docs/api.md", 1))

    def test_rejects_a_location_past_the_end(self):
        document = Document.create("README.md", MARKDOWN)
        with pytest.raises(DomainValidationError):
            document.excerpt(SourceLocation.at("README.md", 99))

    def test_rejects_a_location_before_an_embedded_fragment(self):
        docstring = Document.create(
            "src/client.py", "Fetch.", DocumentKind.DOCSTRING, line_offset=100
        )
        with pytest.raises(DomainValidationError):
            docstring.excerpt(SourceLocation.at("src/client.py", 5))

    def test_rejects_zero_and_negative_document_lines(self):
        document = Document.create("README.md", MARKDOWN)
        with pytest.raises(DomainValidationError):
            document.locate(0)

    def test_path_is_normalised(self):
        document = Document.create("docs\\api.md", MARKDOWN)
        assert str(document.path) == "docs/api.md"
