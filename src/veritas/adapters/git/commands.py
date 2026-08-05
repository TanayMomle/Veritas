"""The subprocess boundary, and the only place Veritas runs another program.

Everything here is plumbing rather than porcelain: ``ls-tree``, ``diff`` and
``cat-file`` have output formats git treats as a contract, whereas ``git log``
and friends are shaped by configuration a repository can change. A parser built
on porcelain output is a parser that breaks on somebody else's ``~/.gitconfig``.

Three rules make the boundary safe:

* **No shell.** Every call is a fixed argument vector passed to
  :func:`subprocess.run` with ``shell=False``. No revision, path or repository
  name is ever interpolated into a command string, so there is nothing for a
  branch called ``; rm -rf /`` to escape from.
* **Revisions are validated first.** :func:`ensure_revision` rejects anything
  that is not a plausible revision before it reaches an argument vector. That is
  belt-and-braces beside the point above - its real job is refusing a leading
  ``-``, which git would read as an option rather than a revision.
* **The environment is pinned.** Locale and pager are fixed so output cannot
  change under a differently configured machine.

And one rule makes it fast. Reading a file per ``git show`` is one process per
file: indexing a base and a head revision of a real repository spawns thousands
of them, and process creation dominates the run. :class:`GitCatFile` holds a
single ``git cat-file --batch`` process open and streams every blob through it.

The property that follows is the one worth stating: **the number of git processes
an analysis spends is constant in the size of the repository.** A pull-request
run is six - one ``rev-parse`` to find the root, three ``ls-tree`` (head and base
for the symbol tables, head again for the documents), one ``diff``, and one
``cat-file`` for every blob at both revisions. Ten files or ten thousand, it is
still six.
"""

from __future__ import annotations

import contextlib
import os
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path
from types import TracebackType
from typing import IO, Final

from veritas.shared.errors import SourceUnavailableError

__all__ = ["GitCatFile", "ensure_revision", "run_git"]

#: What a revision may look like. Deliberately permissive about the middle of the
#: string - ``origin/feature/a_b.c`` and ``HEAD~2`` are all ordinary - and strict
#: about the first character, because a leading dash is an option to git and a
#: revision to us. Whitespace and NUL are refused because they are separators in
#: the formats parsed below.
_REVISION: Final = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./~^{}@-]*$")

#: Forced on every invocation. ``LC_ALL`` keeps git's messages parseable, the
#: pager would otherwise block waiting for a terminal that is not there, and the
#: prompt would block waiting for credentials this adapter never supplies.
_FORCED: Final[dict[str, str]] = {
    "GIT_PAGER": "cat",
    "GIT_TERMINAL_PROMPT": "0",
    "LC_ALL": "C",
}

#: Removed from every invocation. Each of these overrides ``cwd``, so a Veritas
#: run inside a git hook or a ``git rebase --exec`` would silently read the outer
#: repository instead of the one it was pointed at.
_STRIPPED: Final[frozenset[str]] = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_COMMON_DIR",
        "GIT_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_WORK_TREE",
    }
)


#: How long any single git invocation may take before it is abandoned. A
#: repository on a dead network mount must not pin a worker forever.
DEFAULT_TIMEOUT_SECONDS: Final = 60

#: ``git`` is resolved through ``PATH`` rather than pinned to an absolute path.
#: Which git to use is a property of the environment Veritas was started in - a
#: toolchain shim, a nix profile, a container - and hard-coding one would be
#: wrong on most machines and unportable on all of them.
_GIT: Final = "git"

#: Fields in a ``cat-file --batch`` reply that carries content: sha, type, size.
#: A shorter reply is ``<name> missing``, which is an answer rather than a fault.
_CONTENT_FIELDS: Final = 3


def _environment() -> dict[str, str]:
    """Return the environment a git invocation runs under.

    An overlay on the real environment rather than a replacement: git needs
    ``PATH`` to be found at all, and on Windows a process without ``SystemRoot``
    does not start.
    """
    inherited = {key: value for key, value in os.environ.items() if key not in _STRIPPED}
    return {**inherited, **_FORCED}


def ensure_revision(revision: str) -> str:
    """Return ``revision`` unchanged, having checked it is one.

    Raises:
        SourceUnavailableError: If it could be mistaken for an option or
            contains a character the parsed formats use as a separator.
    """
    if not _REVISION.match(revision):
        raise SourceUnavailableError(
            "Not a usable git revision", revision=revision, pattern=_REVISION.pattern
        )
    return revision


def run_git(
    root: Path,
    arguments: Sequence[str],
    *,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> str:
    """Run one git command in ``root`` and return its standard output.

    Args:
        root: The repository working directory.
        arguments: The git sub-command and its options, without ``git`` itself.
        timeout: Seconds to wait before abandoning the process.

    Raises:
        SourceUnavailableError: If git is absent, failed, or did not finish.
            Every failure mode of an external program is the same fact to a
            caller: this revision could not be read.
    """
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv; see _GIT
            [_GIT, *arguments],
            cwd=root,
            capture_output=True,
            check=False,
            shell=False,
            timeout=timeout,
            env=_environment(),
        )
    except FileNotFoundError:
        raise SourceUnavailableError(
            "git is not installed or not on PATH", root=str(root)
        ) from None
    except subprocess.TimeoutExpired:
        raise SourceUnavailableError(
            "git did not finish in time",
            root=str(root),
            command=" ".join(arguments),
            timeout=timeout,
        ) from None
    except OSError as error:
        raise SourceUnavailableError(
            "git could not be started",
            root=str(root),
            reason=error.strerror or str(error),
        ) from None

    if completed.returncode != 0:
        raise SourceUnavailableError(
            "git reported an error",
            root=str(root),
            command=" ".join(arguments),
            status=completed.returncode,
            detail=_decode(completed.stderr).strip(),
        )
    return _decode(completed.stdout)


def _decode(raw: bytes) -> str:
    """Return git's output as text, tolerating a path that is not UTF-8.

    ``surrogateescape`` rather than a hard failure: one file with a Latin-1 name
    must not make a repository unanalysable, and such a path simply resolves to
    nothing when it is read back.
    """
    return raw.decode("utf-8", errors="surrogateescape")


class GitCatFile:
    """One long-lived ``git cat-file --batch`` process, read one path at a time.

    The batch protocol is a request line per object and a reply of either
    ``<sha> <type> <size>\\n<size bytes>\\n`` or ``<name> missing\\n``. Holding
    the process open is what turns *files* git invocations into *one*.

    Not thread-safe, and deliberately so: it owns two pipes and a request/reply
    protocol with no framing beyond order. One provider, one analysis, one
    caller.
    """

    def __init__(self, root: Path) -> None:
        """Prepare a reader for the repository at ``root``. Starts nothing yet."""
        self._root = root
        self._process: subprocess.Popen[bytes] | None = None

    def read(self, revision: str, path: str) -> bytes | None:
        """Return the bytes of ``path`` at ``revision``, or ``None`` if absent.

        Raises:
            SourceUnavailableError: If git is absent, or the batch process died
                mid-protocol. A dead process leaves the stream unframed, so it
                is closed rather than resynchronised.
        """
        process = self._started()
        stdin, stdout = _pipes(process)
        request = f"{ensure_revision(revision)}:{_requestable(path)}\n".encode(
            errors="surrogateescape"
        )
        try:
            stdin.write(request)
            stdin.flush()
            header = stdout.readline()
        except (BrokenPipeError, OSError) as error:
            self.close()
            raise SourceUnavailableError(
                "The git object reader stopped responding",
                path=path,
                revision=revision,
                reason=error.strerror or str(error),
            ) from None

        if not header:
            self.close()
            raise SourceUnavailableError(
                "The git object reader exited unexpectedly", path=path, revision=revision
            )
        fields = header.split()
        # ``missing``, ``ambiguous`` and ``dangling`` all arrive as a two-field
        # reply with no payload. None of them is an error: a path absent at a
        # revision is the ordinary case when two revisions are compared.
        if len(fields) < _CONTENT_FIELDS:
            return None
        return self._payload(stdout, int(fields[2]), path=path, revision=revision)

    def _payload(self, stdout: IO[bytes], size: int, *, path: str, revision: str) -> bytes:
        """Return exactly ``size`` bytes of content, then consume the delimiter.

        Raises:
            SourceUnavailableError: If the stream ended early, which would leave
                every later reply misaligned.
        """
        content = stdout.read(size)
        stdout.read(1)  # the newline git writes after every payload
        if len(content) != size:
            self.close()
            raise SourceUnavailableError(
                "The git object reader returned a truncated object",
                path=path,
                revision=revision,
                expected=size,
            )
        return content

    def close(self) -> None:
        """Stop the reader. Safe to call repeatedly, and never raises."""
        process = self._process
        self._process = None
        if process is None:
            return
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                with contextlib.suppress(OSError):
                    stream.close()
        try:
            process.wait(timeout=DEFAULT_TIMEOUT_SECONDS)
        except (subprocess.TimeoutExpired, OSError):
            process.kill()

    def _started(self) -> subprocess.Popen[bytes]:
        """Return the running process, starting it on first use.

        Raises:
            SourceUnavailableError: If git is absent or could not be started.
        """
        if self._process is not None:
            return self._process
        try:
            self._process = subprocess.Popen(  # noqa: S603 - fixed argv; see _GIT
                [_GIT, "cat-file", "--batch"],
                cwd=self._root,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
                env=_environment(),
            )
        except FileNotFoundError:
            raise SourceUnavailableError(
                "git is not installed or not on PATH", root=str(self._root)
            ) from None
        except OSError as error:
            raise SourceUnavailableError(
                "The git object reader could not be started",
                root=str(self._root),
                reason=error.strerror or str(error),
            ) from None
        return self._process

    def __enter__(self) -> GitCatFile:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


def _requestable(path: str) -> str:
    """Return ``path`` unchanged, having checked it fits in a batch request.

    The ``--batch`` protocol is one request per **line**, so a path containing a
    newline would be read as one request and part of another - and a repository
    can legitimately contain such a file on any filesystem that allows it. A file
    named ``notes\\nHEAD:secrets.env`` would otherwise make the reader return a
    different object than the one it was asked for, and every reply after it
    would be misaligned.

    Raising rather than dropping: the indexer turns this into a
    ``file_unreadable`` diagnostic for that one file, which is a visible coverage
    gap rather than a silent omission.

    Raises:
        SourceUnavailableError: If the path cannot be requested unambiguously.
    """
    if "\n" in path or "\r" in path or "\0" in path:
        raise SourceUnavailableError(
            "Path contains a line separator and cannot be read from git", path=path
        )
    return path


def _pipes(process: subprocess.Popen[bytes]) -> tuple[IO[bytes], IO[bytes]]:
    """Return the reader's pipes, narrowing away the optionality of ``Popen``.

    Raises:
        SourceUnavailableError: If either pipe is missing, which can only happen
            if the process was constructed without them.
    """
    if process.stdin is None or process.stdout is None:
        raise SourceUnavailableError("The git object reader has no usable pipes")
    return process.stdin, process.stdout
