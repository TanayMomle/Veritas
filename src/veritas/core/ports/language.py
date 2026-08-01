"""Port: turning source code into symbols.

One implementation per language. Veritas ships Python first and deliberately
goes deep rather than wide - a shallow adapter for five languages produces
shallow findings in all five. This interface is the seam that makes adding the
sixth a contained change rather than a refactor.

Implementations must not import, execute or evaluate the code they parse.
Analysis runs against untrusted repositories; parsing is the only safe contract.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import PurePosixPath

from veritas.core.models.symbols import Symbol

__all__ = ["LanguageAdapter"]


class LanguageAdapter(ABC):
    """Extracts symbols from source files of a single language."""

    @property
    @abstractmethod
    def language(self) -> str:
        """Canonical lowercase language name, for example ``python``."""

    @property
    @abstractmethod
    def file_extensions(self) -> frozenset[str]:
        """Extensions this adapter handles, each including the leading dot."""

    @abstractmethod
    def parse(self, path: PurePosixPath, source: str) -> tuple[Symbol, ...]:
        """Return every symbol declared in ``source``.

        Args:
            path: Repository-relative path, used to build qualified names and
                to anchor locations.
            source: File contents.

        Returns:
            Symbols in declaration order. An empty tuple is a valid result for a
            file that declares nothing.

        Raises:
            ParseError: If the file cannot be parsed. Callers must treat this as
                a per-file degradation and continue: one unparseable file must
                never abort an analysis run.
        """

    def supports(self, path: PurePosixPath) -> bool:
        """Return whether this adapter can parse ``path``.

        The default matches on file extension, which is correct for every
        language Veritas targets today. Override for languages that need to
        inspect content, such as extensionless scripts with a shebang.
        """
        return path.suffix.lower() in self.file_extensions
