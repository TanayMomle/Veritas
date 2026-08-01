"""Source locations.

Every claim, every piece of evidence and every finding is anchored to a
:class:`SourceLocation`. This is what turns a verdict into a citation: the
difference between "the README looks stale" and "``README.md:42`` says
``timeout=30``; ``src/client.py:88`` says ``60``".
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath, PurePosixPath

from veritas.shared.errors import DomainValidationError
from veritas.shared.paths import normalize_repo_path

__all__ = ["SourceLocation"]


@dataclass(frozen=True, slots=True)
class SourceLocation:
    """A 1-indexed, inclusive line span inside a repository-relative file.

    Prefer the :meth:`at` and :meth:`span` constructors: they accept ``str`` and
    ``pathlib`` paths and normalise them, whereas the generated constructor is
    typed to require an already-canonical :class:`~pathlib.PurePosixPath`.

    Columns are 0-indexed and optional. Line-level precision is enough for
    documentation findings; columns are carried when a parser supplies them so
    the remediation layer can rewrite a fragment rather than a whole line.
    """

    path: PurePosixPath
    start_line: int
    end_line: int
    start_column: int | None = None
    end_column: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", normalize_repo_path(self.path))

        if self.start_line < 1:
            raise DomainValidationError(
                "Line numbers are 1-indexed", path=str(self.path), start_line=self.start_line
            )
        if self.end_line < self.start_line:
            raise DomainValidationError(
                "Location ends before it starts",
                path=str(self.path),
                start_line=self.start_line,
                end_line=self.end_line,
            )
        for name, column in (("start_column", self.start_column), ("end_column", self.end_column)):
            if column is not None and column < 0:
                raise DomainValidationError(
                    "Column numbers are 0-indexed", path=str(self.path), **{name: column}
                )

    @classmethod
    def at(cls, path: str | PurePath, line: int) -> SourceLocation:
        """Return a single-line location."""
        return cls(path=PurePosixPath(str(path)), start_line=line, end_line=line)

    @classmethod
    def span(cls, path: str | PurePath, start_line: int, end_line: int) -> SourceLocation:
        """Return a multi-line location."""
        return cls(path=PurePosixPath(str(path)), start_line=start_line, end_line=end_line)

    @property
    def line_count(self) -> int:
        """Number of lines covered, inclusive of both ends."""
        return self.end_line - self.start_line + 1

    @property
    def sort_key(self) -> tuple[str, int, int]:
        """Ordering key for deterministic report output."""
        return (str(self.path), self.start_line, self.end_line)

    def contains(self, other: SourceLocation) -> bool:
        """Return whether ``other`` lies entirely within this location."""
        return (
            self.path == other.path
            and self.start_line <= other.start_line
            and other.end_line <= self.end_line
        )

    def shifted(self, offset: int) -> SourceLocation:
        """Return this location moved by ``offset`` lines.

        Used to map a location inside an extracted fragment - a docstring, a
        fenced code block - back onto the file that contains it.
        """
        if self.start_line + offset < 1:
            raise DomainValidationError(
                "Shifting would move the location above line 1",
                path=str(self.path),
                start_line=self.start_line,
                offset=offset,
            )
        return SourceLocation(
            path=self.path,
            start_line=self.start_line + offset,
            end_line=self.end_line + offset,
            start_column=self.start_column,
            end_column=self.end_column,
        )

    def __str__(self) -> str:
        if self.start_line == self.end_line:
            return f"{self.path}:{self.start_line}"
        return f"{self.path}:{self.start_line}-{self.end_line}"
