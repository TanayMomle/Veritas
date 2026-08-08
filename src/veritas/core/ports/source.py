"""Port: reading a repository at a revision.

Deliberately narrow and read-only. The engine needs three things from a source
of code - what files exist, what they contain, and what a diff touched - and
nothing else. A local checkout, a GitHub App and an in-memory fixture can all
satisfy that, which is precisely why the analysis pipeline can be exercised end
to end in a unit test with no network and no clone.

Named ``SourceProvider`` rather than ``Repository`` on purpose: "repository"
already means two different things in this codebase, and reports have their own
store in :mod:`veritas.core.ports.reporting`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import PurePosixPath

__all__ = ["SourceProvider"]


class SourceProvider(ABC):
    """Read-only access to repository contents at specific revisions."""

    @property
    @abstractmethod
    def identifier(self) -> str:
        """Human-readable name of the source, such as ``owner/name``."""

    @abstractmethod
    def list_files(self, revision: str, prefixes: Sequence[str] = ()) -> tuple[PurePosixPath, ...]:
        """Return repository-relative paths present at ``revision``.

        Args:
            revision: Commit SHA, branch, tag, or an implementation-defined
                token such as ``"HEAD"`` or ``"WORKTREE"``.
            prefixes: Optional path prefixes to restrict the listing to.

        Raises:
            SourceUnavailableError: If the revision cannot be read.
        """

    @abstractmethod
    def read_text(self, path: PurePosixPath, revision: str) -> str | None:
        """Return the contents of ``path`` at ``revision``.

        Returns ``None`` when the file does not exist at that revision, which is
        an ordinary outcome when comparing two revisions and must not raise.

        Raises:
            SourceUnavailableError: If the revision itself cannot be read, or
                the content is not decodable text.
        """

    def size(self, path: PurePosixPath, revision: str) -> int | None:
        """Return the byte length of ``path`` at ``revision``, if it is cheap to know.

        Deliberately **not** abstract, and deliberately allowed to answer
        ``None``. A caller uses this to refuse a file *before*
        :meth:`read_text` allocates it: the file-size ceiling exists to stop a
        pathological repository exhausting memory, and a ceiling applied after
        the read has already happened cannot do that.

        ``None`` means "not known without reading", which is the honest answer
        for an in-memory or streamed source. A caller must then fall back to
        checking the length it read, which is where the ceiling was enforced
        before this method existed - so an implementation that does not
        override this is no worse off than it was, only no better.

        Returns ``None`` when the file does not exist, for the same reason
        :meth:`read_text` does.
        """
        del path, revision
        return None

    @abstractmethod
    def changed_paths(self, base_revision: str, head_revision: str) -> tuple[PurePosixPath, ...]:
        """Return paths that differ between two revisions.

        Includes additions, modifications and deletions. This is the input to
        incremental analysis: it bounds the work, but it is never the evidence -
        that always comes from the symbol table.

        Raises:
            SourceUnavailableError: If either revision cannot be read.
        """
