"""Reading a git repository at two revisions.

:class:`LocalSourceProvider` answers to one revision and refuses
``changed_paths``; this provider is the version-control adapter
``docs/adr/0007-cli-report-surface.md`` said that refusal was waiting for. With
it, the pipeline can index a base and a head, and ``V006`` and ``V008`` can reach
a verdict for the first time.

**It reads a checkout; it never produces one.** Cloning, fetching and
authenticating are somebody else's job - a CI checkout step, or the worker that
hosts the GitHub App. Keeping them out means this adapter has no credentials, no
network and no failure mode that is not "git said no", which is also what lets
the whole pull-request workflow be exercised against a repository built in a
temporary directory.

Paths are read from git's index rather than from the filesystem, so nothing
untracked, ignored or symlinked into another tree can enter the symbol table. The
traversal hazards :class:`LocalSourceProvider` guards against by hand do not
arise here: git already refuses to record a path outside the repository, and
every path is checked again through
:func:`~veritas.shared.paths.normalize_repo_path` before it is used.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from types import TracebackType

from veritas.adapters.git.commands import GitCatFile, ensure_revision, run_git
from veritas.core.ports.source import SourceProvider
from veritas.shared.errors import SourceUnavailableError
from veritas.shared.paths import normalize_repo_path

__all__ = ["GitSourceProvider"]


class GitSourceProvider(SourceProvider):
    """A git repository on this machine, read at any revision it holds."""

    def __init__(self, root: Path, *, identifier: str | None = None) -> None:
        """Build the provider.

        Args:
            root: Any directory inside the repository. The working root is
                resolved through git rather than assumed, so a provider built
                from a subdirectory still reports repository-relative paths.
            identifier: What the repository is called in a report. Defaults to
                the working root's directory name - which is a directory name,
                not an ``owner/name``, so a forge adapter supplies its own.

        Raises:
            SourceUnavailableError: If ``root`` is not inside a git repository.
        """
        resolved = root.resolve(strict=False)
        if not resolved.is_dir():
            raise SourceUnavailableError(
                "Analysis target is not an existing directory", path=str(root)
            )
        top = run_git(resolved, ["rev-parse", "--show-toplevel"]).strip()
        if not top:
            raise SourceUnavailableError("Not a git repository", path=str(resolved))
        self._root = Path(top).resolve(strict=False)
        self._identifier = identifier or self._root.name or str(self._root)
        self._objects = GitCatFile(self._root)

    @property
    def root(self) -> Path:
        """The repository's working root, as git reports it."""
        return self._root

    @property
    def identifier(self) -> str:
        return self._identifier

    def list_files(self, revision: str, prefixes: Sequence[str] = ()) -> tuple[PurePosixPath, ...]:
        """Return every file tracked at ``revision``, sorted.

        Raises:
            SourceUnavailableError: If the revision cannot be read.
        """
        listing = run_git(
            self._root, ["ls-tree", "-r", "-z", "--name-only", ensure_revision(revision)]
        )
        return self._paths(listing, prefixes)

    def read_text(self, path: PurePosixPath, revision: str) -> str | None:
        """Return the contents of ``path`` at ``revision``, or ``None`` if absent.

        Raises:
            SourceUnavailableError: If the revision cannot be read, the path
                escapes the repository, or the contents are not decodable text.
        """
        blob = self._objects.read(revision, str(_within(path)))
        if blob is None:
            return None
        try:
            return blob.decode("utf-8")
        except UnicodeDecodeError:
            raise SourceUnavailableError(
                "File contents are not valid UTF-8 text", path=str(path), revision=revision
            ) from None

    def changed_paths(self, base_revision: str, head_revision: str) -> tuple[PurePosixPath, ...]:
        """Return every path that differs between the two revisions.

        Additions, modifications, deletions and both halves of a rename, because
        a caller bounding a review surface needs the path a comment would land
        on and the path a symbol left.

        Raises:
            SourceUnavailableError: If either revision cannot be read.
        """
        listing = run_git(
            self._root,
            [
                "diff",
                "--name-only",
                "-z",
                "--no-renames",
                ensure_revision(base_revision),
                ensure_revision(head_revision),
            ],
        )
        return self._paths(listing, ())

    def changed_lines(
        self, base_revision: str, head_revision: str
    ) -> dict[PurePosixPath, frozenset[int]]:
        """Return the head-revision lines each changed file added or altered.

        Beyond what :meth:`changed_paths` can say, and necessary rather than
        merely nicer: a forge accepts a review comment only on a line inside the
        diff, and rejecting one comment rejects the whole review. Knowing the
        file is not enough - a stale sentence on line 5 of a guide whose line 100
        was edited is in a changed *file* and not in a changed *hunk*.

        Deleted files and binary files contribute nothing: there is no line at
        head to attach anything to.

        Raises:
            SourceUnavailableError: If either revision cannot be read.
        """
        unified = run_git(
            self._root,
            [
                # Paths verbatim rather than C-quoted, so a non-ASCII name parses
                # as itself instead of as an escape sequence.
                "-c",
                "core.quotePath=false",
                "diff",
                "--unified=0",
                "--no-renames",
                "--no-color",
                ensure_revision(base_revision),
                ensure_revision(head_revision),
            ],
        )
        return _hunks(unified)

    def close(self) -> None:
        """Release the git object reader. Safe to call repeatedly."""
        self._objects.close()

    def __enter__(self) -> GitSourceProvider:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def _paths(self, listing: str, prefixes: Sequence[str]) -> tuple[PurePosixPath, ...]:
        """Return the NUL-separated ``listing`` as sorted repository paths.

        Git emits paths with ``-z`` precisely so a newline in a filename cannot
        forge a record. A path that will not normalise is dropped rather than
        raising: it is one file missing from the analysis, and refusing the whole
        revision over it would be the larger failure.
        """
        found: list[PurePosixPath] = []
        for entry in listing.split("\0"):
            if not entry:
                continue
            try:
                found.append(normalize_repo_path(PurePosixPath(entry)))
            except ValueError:
                continue
        found.sort(key=str)
        if not prefixes:
            return tuple(found)
        return tuple(path for path in found if _matches(path, prefixes))


#: The head side of a unified hunk header: ``@@ -12,3 +14,5 @@``. The count is
#: optional and means one when absent; a count of zero is a pure deletion, which
#: has no head line to comment on.
_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")

#: The head side of a file header. ``/dev/null`` marks a deletion.
_HEAD_FILE = re.compile(r"^\+\+\+ (?:b/)?(.*)$")


def _hunks(unified: str) -> dict[PurePosixPath, frozenset[int]]:
    """Return ``{path: head lines}`` from ``git diff --unified=0`` output.

    A deliberately small parser over two line shapes. Anything it does not
    recognise contributes nothing, which costs a comment and never invents one:
    a path that will not normalise, a binary file, a deletion.
    """
    found: dict[PurePosixPath, set[int]] = {}
    current: PurePosixPath | None = None
    for line in unified.splitlines():
        header = _HEAD_FILE.match(line)
        if header is not None:
            current = _changed_file(header.group(1))
            continue
        hunk = _HUNK.match(line)
        if hunk is None or current is None:
            continue
        start = int(hunk.group(1))
        count = 1 if hunk.group(2) is None else int(hunk.group(2))
        found.setdefault(current, set()).update(range(start, start + count))
    return {path: frozenset(lines) for path, lines in found.items() if lines}


def _changed_file(raw: str) -> PurePosixPath | None:
    """Return the head-side path of a file header, or ``None`` if there is none."""
    if raw == "/dev/null":
        return None
    try:
        return normalize_repo_path(PurePosixPath(raw))
    except ValueError:
        return None


def _within(path: PurePosixPath) -> PurePosixPath:
    """Return ``path`` as a safe repository-relative path.

    Raises:
        SourceUnavailableError: If it escapes the repository. Reached only by a
            caller that invented a path rather than taking one from
            :meth:`GitSourceProvider.list_files`.
    """
    try:
        return normalize_repo_path(path)
    except ValueError as error:
        raise SourceUnavailableError(
            "Path escapes the repository root", path=str(path), reason=str(error)
        ) from None


def _matches(path: PurePosixPath, prefixes: Sequence[str]) -> bool:
    """Return whether ``path`` starts with any of ``prefixes``.

    String prefixes, matching :class:`LocalSourceProvider` and the port's other
    implementations exactly - including their shared over-breadth, recorded as
    debt item 21. Two providers disagreeing about what ``--include`` selects
    would be worse than one documented imprecision.
    """
    text = str(path)
    return any(text.startswith(prefix) for prefix in prefixes)
