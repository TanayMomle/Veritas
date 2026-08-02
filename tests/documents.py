"""Helpers for the documentation-extraction tests.

Every test that needs a document goes through here, so the repository path a
fixture is read under is stated once. It matters for the same reason it does in
:mod:`tests.parsing`: a docstring's claims are anchored to the file it was
lifted out of, and a golden snapshot only compares if both halves agree on what
that file is called.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from tests.fakes import InMemorySourceProvider
from veritas.adapters.parsing import PythonAdapter, PythonDocstringSource
from veritas.analysis.code import LanguageRegistry, SymbolIndexer
from veritas.analysis.docs import (
    ClaimPipeline,
    DocstringExtractor,
    DocumentBinding,
    DocumentCollector,
    ExtractionOutput,
    MarkdownCodeExtractor,
    MarkdownExtractor,
    MarkdownProseExtractor,
    MarkdownSource,
)
from veritas.analysis.docs.provenance import ExtractionResult
from veritas.core.models import Document, DocumentKind, SymbolTable

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "docs"

#: Where fixture documentation is pretended to live.
MARKDOWN_PATH = "README.md"
MODULE_PATH = "src/kitchen/documented.py"
NEAR_MISS_PATH = "docs/near_misses.md"
NEAR_MISS_MODULE_PATH = "src/kitchen/near_misses.py"


def markdown(content: str, *, path: str = MARKDOWN_PATH) -> Document:
    """Return a Markdown document over ``content``."""
    return Document.create(path, content, DocumentKind.MARKDOWN)


def docstring(content: str, *, path: str = MODULE_PATH, line_offset: int = 0) -> Document:
    """Return a docstring document over ``content``."""
    return Document.create(path, content, DocumentKind.DOCSTRING, line_offset=line_offset)


def read(extractor: MarkdownExtractor, content: str) -> ExtractionOutput:
    """Return what ``extractor`` makes of a Markdown fragment."""
    return extractor.read(markdown(content))


def claims_of(extractor: MarkdownExtractor, content: str) -> tuple[str, ...]:
    """Return a readable summary of what a Markdown fragment claims."""
    return tuple(
        f"{item.claim.kind.value}:{item.claim.describe()}"
        for item in read(extractor, content).claims
    )


def build_pipeline() -> ClaimPipeline:
    """Return the pipeline every extraction rule is wired into."""
    return ClaimPipeline(
        collector=DocumentCollector.of(MarkdownSource(), PythonDocstringSource()),
        extractors=(MarkdownCodeExtractor(), MarkdownProseExtractor()),
        docstrings=DocstringExtractor(),
    )


def extract(bindings: Sequence[DocumentBinding]) -> ExtractionResult:
    """Return the claims in already-built bindings."""
    return build_pipeline().extract(bindings)


def fixture_source(name: str) -> str:
    """Return the contents of a fixture under ``tests/fixtures/docs``."""
    return (FIXTURE_ROOT / name).read_text(encoding="utf-8")


def fixture_repository(files: dict[str, str]) -> InMemorySourceProvider:
    """Return a one-revision repository holding ``files``."""
    return InMemorySourceProvider({"head": files})


def symbols_for(files: dict[str, str]) -> SymbolTable:
    """Return the symbol table for a repository of fixture files."""
    indexer = SymbolIndexer(LanguageRegistry.of(PythonAdapter()))
    return indexer.index(fixture_repository(files), "head").table


def run_pipeline(files: dict[str, str]) -> ExtractionResult:
    """Return every claim a repository's documentation makes."""
    provider = fixture_repository(files)
    return build_pipeline().run(provider, "head", symbols=symbols_for(files))


def docstring_documents(source: str, *, path: str = MODULE_PATH) -> tuple[Document, ...]:
    """Return the docstring documents a Python source file contains."""
    found = PythonDocstringSource().documents(PurePosixPath(path), source)
    return tuple(item.document for item in found)


def kitchen_sink_claims() -> ExtractionResult:
    """Return every claim the golden fixture pair makes.

    One repository, one revision: a README that exercises every Markdown rule
    and a module that exercises every docstring rule, read together so the
    snapshot pins the pipeline rather than a single extractor.
    """
    return run_pipeline(
        {
            MARKDOWN_PATH: fixture_source("kitchen_sink.md"),
            MODULE_PATH: fixture_source("documented.py"),
        }
    )


def near_miss_claims() -> ExtractionResult:
    """Return whatever the precision fixtures yield. It must be nothing.

    Both documentation shapes are covered: a Markdown page of constructs that
    look like claims, and a module of docstrings that assert only behaviour.
    """
    return run_pipeline(
        {
            NEAR_MISS_PATH: fixture_source("near_misses.md"),
            NEAR_MISS_MODULE_PATH: fixture_source("near_misses.py"),
        }
    )
