"""Reading a checkout on this machine.

The working tree is a single revision and Veritas is given no way to reconstruct
another one: :meth:`LocalSourceProvider.changed_paths` refuses rather than
shelling out to git. That is deliberate for this phase. A diff would let
``V006`` and ``V008`` reach a verdict, but it would also put a subprocess, a
revision-parsing dialect and a second failure mode into the layer that decides
what the oracle is built from - and a full scan is a mode
``docs/adr/0006-verification-evidence-and-abstention.md`` explicitly provides
for, not a degraded one.

Two traversal rules keep a repository from reaching outside itself:

* symlinks are never followed, in either direction. A link is not read as a file
  and not descended as a directory, so a link into ``/etc`` cannot be indexed and
  a cycle cannot hang the walk;
* every path is canonicalised through
  :func:`~veritas.shared.paths.normalize_repo_path` and checked against the root
  with :func:`~veritas.shared.paths.is_within` before it is opened.

Neither is theoretical. Analysis runs against untrusted input, and a finding
renders a path verbatim into output a human is invited to trust.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path, PurePosixPath
from typing import Final

from veritas.core.ports.source import SourceProvider
from veritas.shared.errors import SourceUnavailableError
from veritas.shared.paths import is_within, normalize_repo_path

__all__ = ["EXCLUDED_DIRECTORIES", "WORKTREE", "LocalSourceProvider"]

#: The only revision this provider answers to. Named rather than empty so an
#: incremental caller fails loudly instead of silently analysing head twice.
WORKTREE: Final = "WORKTREE"

#: Directories that are never descended. Version-control metadata, virtual
#: environments, caches and vendored trees: all of them contain code that is not
#: this repository's, and indexing them poisons the symbol table with names the
#: documentation never meant.
EXCLUDED_DIRECTORIES: Final[frozenset[str]] = frozenset(
    {
        ".bzr",
        ".eggs",
        ".git",
        ".hg",
        ".mypy_cache",
        ".nox",
        ".pytest_cache",
        ".ruff_cache",
        ".svn",
        ".tox",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "site-packages",
        "venv",
    }
)


class LocalSourceProvider(SourceProvider):
    """A directory on this machine, read at :data:`WORKTREE`."""

    def __init__(
        self,
        root: Path,
        *,
        identifier: str | None = None,
        excluded_directories: frozenset[str] = EXCLUDED_DIRECTORIES,
    ) -> None:
        """Build the provider.

        Args:
            root: The repository root. Must exist and be a directory.
            identifier: What to call the repository in a report. Defaults to the
                resolved directory name.
            excluded_directories: Directory names that are never descended.

        Raises:
            SourceUnavailableError: If ``root`` is not an existing directory.
        """
        resolved = root.resolve(strict=False)
        if not resolved.is_dir():
            raise SourceUnavailableError(
                "Analysis target is not an existing directory", path=str(root)
            )
        self._root = resolved
        self._identifier = identifier or resolved.name or str(resolved)
        self._excluded = excluded_directories

    @property
    def root(self) -> Path:
        """The resolved repository root."""
        return self._root

    @property
    def identifier(self) -> str:
        return self._identifier

    def list_files(self, revision: str, prefixes: Sequence[str] = ()) -> tuple[PurePosixPath, ...]:
        """Return every readable file under the root, sorted.

        Raises:
            SourceUnavailableError: If ``revision`` is not :data:`WORKTREE`.
        """
        self._require_worktree(revision)
        found = sorted(self._walk(self._root), key=str)
        if not prefixes:
            return tuple(found)
        return tuple(path for path in found if _matches(path, prefixes))

    def read_text(self, path: PurePosixPath, revision: str) -> str | None:
        """Return the contents of ``path``, or ``None`` if it does not exist.

        Raises:
            SourceUnavailableError: If ``revision`` is not :data:`WORKTREE`, if
                the path escapes the repository, or if the contents are not
                decodable text.
        """
        self._require_worktree(revision)
        candidate = self._resolve(path)
        if not candidate.is_file():
            return None
        try:
            return candidate.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise SourceUnavailableError(
                "File contents are not valid UTF-8 text", path=str(path)
            ) from None
        except OSError as error:
            raise SourceUnavailableError(
                "File could not be read", path=str(path), reason=error.strerror or str(error)
            ) from None

    def size(self, path: PurePosixPath, revision: str) -> int | None:
        """Return the file's byte length from its metadata, without reading it.

        Raises:
            SourceUnavailableError: If ``revision`` is not :data:`WORKTREE`, or
                the path escapes the repository.
        """
        self._require_worktree(revision)
        candidate = self._resolve(path)
        try:
            return candidate.stat().st_size
        except OSError:
            return None

    def changed_paths(self, base_revision: str, head_revision: str) -> tuple[PurePosixPath, ...]:
        """Always refuses: a working tree is one revision.

        Raises:
            SourceUnavailableError: Always.
        """
        raise SourceUnavailableError(
            "A working tree holds one revision; comparing two needs a version-control adapter",
            base_revision=base_revision,
            head_revision=head_revision,
        )

    def _require_worktree(self, revision: str) -> None:
        """Reject any revision this provider cannot produce."""
        if revision != WORKTREE:
            raise SourceUnavailableError(
                "This provider reads the working tree only",
                revision=revision,
                supported=WORKTREE,
            )

    def _resolve(self, path: PurePosixPath) -> Path:
        """Return the filesystem path for a repository-relative ``path``.

        Raises:
            SourceUnavailableError: If the path escapes the repository root.
        """
        relative = normalize_repo_path(path)
        candidate = self._root / Path(*relative.parts)
        if not is_within(self._root, candidate):
            raise SourceUnavailableError(
                "Path escapes the repository root", path=str(path), root=str(self._root)
            )
        return candidate

    def _walk(self, directory: Path) -> Iterator[PurePosixPath]:
        """Yield every readable file under ``directory``, symlinks excluded.

        Iterative rather than recursive. A repository is untrusted input and
        directory nesting is free to create, so a recursive walk hands an
        attacker the interpreter's stack limit: a thousand nested directories
        would end an analysis with a ``RecursionError`` instead of a report.
        An explicit stack has no such ceiling, and the traversal order is
        unchanged because the stack is seeded and extended in reverse.
        """
        pending = [directory]
        while pending:
            current = pending.pop()
            try:
                entries = sorted(current.iterdir(), key=lambda entry: entry.name)
            except OSError:
                # A directory that cannot be listed contributes nothing. The
                # files it holds are simply never scanned, and the counters say
                # so.
                continue
            directories: list[Path] = []
            for entry in entries:
                if entry.is_symlink():
                    continue
                if entry.is_dir():
                    if entry.name not in self._excluded:
                        directories.append(entry)
                elif entry.is_file():
                    yield PurePosixPath(entry.relative_to(self._root).as_posix())
            pending.extend(reversed(directories))


def _matches(path: PurePosixPath, prefixes: Sequence[str]) -> bool:
    """Return whether ``path`` starts with any of ``prefixes``."""
    text = str(path)
    return any(text.startswith(prefix) for prefix in prefixes)
