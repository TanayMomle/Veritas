"""Document sources: which files hold documents, and what shape they are."""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from veritas.analysis.docs.sources import MarkdownSource
from veritas.core.models import DocumentKind


@pytest.fixture
def source():
    return MarkdownSource()


def test_a_markdown_file_is_exactly_one_unowned_document(source):
    (found,) = source.documents(PurePosixPath("README.md"), "# Title\n")
    assert found.owner is None
    assert found.document.kind is DocumentKind.MARKDOWN
    assert found.document.line_offset == 0
    assert found.document.lines == ("# Title",)


def test_the_document_keeps_the_path_it_came_from(source):
    (found,) = source.documents(PurePosixPath("docs/guide.md"), "text")
    assert str(found.document.path) == "docs/guide.md"


@pytest.mark.parametrize("path", ["README.md", "docs/GUIDE.MARKDOWN", "a/b/c.md"])
def test_markdown_paths_are_claimed(source, path):
    assert source.supports(PurePosixPath(path))


@pytest.mark.parametrize("path", ["client.py", "README.rst", "notes.txt", "Makefile"])
def test_other_paths_are_not(source, path):
    assert not source.supports(PurePosixPath(path))


def test_the_source_is_named_for_logs(source):
    assert source.name == "markdown"
