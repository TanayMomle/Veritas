"""Documentation sources.

A :class:`Document` is any text that makes assertions about the code: a Markdown
file, a docstring lifted out of a module, a fenced example block. Modelling all
of them uniformly means the claim extractors, the verifier and the remediation
layer need exactly one representation.

``line_offset`` is what makes embedded documentation work. A docstring extracted
from ``src/client.py`` is its own document for extraction purposes, but its
findings must point at real line numbers in ``src/client.py`` - the offset is
how a location inside the fragment maps back to the file that contains it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import PurePath, PurePosixPath

from veritas.core.models.location import SourceLocation
from veritas.shared.errors import DomainValidationError
from veritas.shared.paths import normalize_repo_path

__all__ = ["Document", "DocumentKind"]


class DocumentKind(StrEnum):
    """The syntax a document is written in."""

    MARKDOWN = "markdown"
    RESTRUCTURED_TEXT = "restructured_text"
    PLAIN_TEXT = "plain_text"
    DOCSTRING = "docstring"
    CODE_COMMENT = "code_comment"


@dataclass(frozen=True, slots=True)
class Document:
    """Text that may contain claims about the code.

    Attributes:
        path: Repository-relative path of the file this text lives in. For an
            embedded document that is the *source file*, not a synthetic name,
            so findings resolve to somewhere a reader can actually open.
        content: The text itself.
        kind: Its syntax.
        line_offset: Number of lines in the containing file that precede
            ``content``. Zero for a standalone file.
    """

    path: PurePosixPath
    content: str
    kind: DocumentKind = DocumentKind.MARKDOWN
    line_offset: int = 0
    _lines: tuple[str, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", normalize_repo_path(self.path))
        if self.line_offset < 0:
            raise DomainValidationError(
                "Line offset must not be negative",
                path=str(self.path),
                line_offset=self.line_offset,
            )
        object.__setattr__(self, "_lines", tuple(self.content.splitlines()))

    @classmethod
    def create(
        cls,
        path: str | PurePath,
        content: str,
        kind: DocumentKind = DocumentKind.MARKDOWN,
        *,
        line_offset: int = 0,
    ) -> Document:
        """Build a document, accepting any path spelling."""
        return cls(
            path=PurePosixPath(str(path)),
            content=content,
            kind=kind,
            line_offset=line_offset,
        )

    @property
    def lines(self) -> tuple[str, ...]:
        """The content split into lines, without terminators."""
        return self._lines

    @property
    def first_line(self) -> int:
        """The file line number of this document's first line."""
        return self.line_offset + 1

    @property
    def last_line(self) -> int:
        """The file line number of this document's last line."""
        return self.line_offset + max(len(self._lines), 1)

    def locate(self, start_line: int, end_line: int | None = None) -> SourceLocation:
        """Return a file-anchored location from document-relative line numbers.

        Args:
            start_line: 1-indexed line within this document.
            end_line: 1-indexed inclusive end line; defaults to ``start_line``.
        """
        if start_line < 1:
            raise DomainValidationError(
                "Document line numbers are 1-indexed", path=str(self.path), start_line=start_line
            )
        resolved_end = start_line if end_line is None else end_line
        return SourceLocation(
            path=self.path,
            start_line=start_line + self.line_offset,
            end_line=resolved_end + self.line_offset,
        )

    def excerpt(self, location: SourceLocation) -> str:
        """Return the text ``location`` refers to.

        Raises:
            DomainValidationError: If the location names another file or falls
                outside this document.
        """
        if location.path != self.path:
            raise DomainValidationError(
                "Location belongs to a different file",
                document=str(self.path),
                location=str(location),
            )
        start = location.start_line - self.line_offset
        end = location.end_line - self.line_offset
        if start < 1 or end > len(self._lines):
            raise DomainValidationError(
                "Location falls outside the document",
                document=str(self.path),
                location=str(location),
                document_lines=len(self._lines),
            )
        return "\n".join(self._lines[start - 1 : end])
