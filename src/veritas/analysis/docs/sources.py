"""Turning a file into the documents it contains.

A Markdown file is one document. A Python file is many: every module, class and
function docstring is documentation in its own right, and each must carry the
line numbers of the file it was lifted out of, or a finding points at nothing a
reader can open.

The seam is here rather than in :mod:`veritas.core.ports` on purpose.
:class:`~veritas.core.ports.SourceProvider` already answers "what does this file
contain"; deciding which *documents* those bytes hold is the engine's own
business, and the only implementation that needs infrastructure - lifting
docstrings with tree-sitter - lives in an adapter above this layer, which the
dependency rule permits.

An embedded document reports the declaration it hangs off, as a location. The
collector uses that to pair it with a symbol by exact span, which is why this
interface returns a location rather than a name: a name would mean deriving
qualified names a second time, and two derivations that drift are two different
answers to "what is this documenting".
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Final

from veritas.core.models.documents import Document, DocumentKind
from veritas.core.models.location import SourceLocation

__all__ = ["MARKDOWN_EXTENSIONS", "DocumentSource", "ExtractedDocument", "MarkdownSource"]

MARKDOWN_EXTENSIONS: Final[frozenset[str]] = frozenset({".md", ".markdown"})


@dataclass(frozen=True, slots=True)
class ExtractedDocument:
    """One document found in a file.

    Attributes:
        document: The text, anchored to the file it came from.
        owner: Span of the declaration the document is attached to, for embedded
            documentation. ``None`` for a standalone file.
    """

    document: Document
    owner: SourceLocation | None = None


class DocumentSource(ABC):
    """Finds the documents inside one kind of file."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Stable identifier used in logs and diagnostics."""

    @property
    @abstractmethod
    def file_extensions(self) -> frozenset[str]:
        """Extensions this source reads, each including the leading dot."""

    @abstractmethod
    def documents(self, path: PurePosixPath, source: str) -> tuple[ExtractedDocument, ...]:
        """Return every document ``source`` contains.

        Raises:
            ParseError: If the file cannot be read at all. Callers must treat
                this as a per-file degradation and continue.
        """

    def supports(self, path: PurePosixPath) -> bool:
        """Return whether this source can read ``path``."""
        return path.suffix.lower() in self.file_extensions


class MarkdownSource(DocumentSource):
    """A Markdown file is exactly one document."""

    @property
    def name(self) -> str:
        return "markdown"

    @property
    def file_extensions(self) -> frozenset[str]:
        return MARKDOWN_EXTENSIONS

    def documents(self, path: PurePosixPath, source: str) -> tuple[ExtractedDocument, ...]:
        """Return the file as a single, unowned document."""
        return (
            ExtractedDocument(
                document=Document(path=path, content=source, kind=DocumentKind.MARKDOWN)
            ),
        )
