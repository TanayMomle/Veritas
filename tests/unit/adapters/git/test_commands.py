"""The subprocess boundary: what it refuses, and how often it spawns.

The batch reader is the reason this module exists rather than a two-line
``git show`` wrapper, so the test that counts processes is the one that matters:
without it, a future simplification back to one process per file passes every
other test here and makes an analysis of a real repository unusably slow.
"""

from __future__ import annotations

import io
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.github import commit, init
from veritas.adapters.git.commands import GitCatFile, ensure_revision, run_git
from veritas.shared.errors import SourceUnavailableError

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


class StubProcess:
    """A batch reader that answers with prepared bytes and then stops.

    Stands in for a process that died mid-protocol. Killing a real one is
    platform-dependent - a write to a dead pipe fails immediately on some
    systems and is buffered on others - and the behaviour under test is what the
    reader does with a short or empty reply, which this states exactly.
    """

    def __init__(self, replies: bytes) -> None:
        self.stdin = io.BytesIO()
        self.stdout = io.BytesIO(replies)
        self.stderr = io.BytesIO()

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        return 0

    def kill(self) -> None:
        return None


def _raising(error: BaseException) -> Callable[..., object]:
    """Return a stand-in for a subprocess call that always fails with ``error``."""

    def fail(*args: object, **kwargs: object) -> object:
        del args, kwargs
        raise error

    return fail


def _answering(replies: bytes) -> Callable[..., StubProcess]:
    """Return a stand-in for ``Popen`` that yields a prepared reader."""

    def start(*args: object, **kwargs: object) -> StubProcess:
        del args, kwargs
        return StubProcess(replies)

    return start


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    root = init(tmp_path / "repo")
    commit(root, {"README.md": "# Guide\n", "src/client.py": "TIMEOUT = 30\n"})
    return root


class TestEnsureRevision:
    @pytest.mark.parametrize(
        "revision",
        ["HEAD", "main", "origin/main", "v1.2.3", "HEAD~2", "abc123", "HEAD^{commit}", "a_b.c"],
    )
    def test_it_accepts_the_spellings_git_uses(self, revision):
        assert ensure_revision(revision) == revision

    @pytest.mark.parametrize(
        "revision",
        [
            "--upload-pack=evil",  # an option, not a revision
            "-n",
            "",
            "head main",  # whitespace separates fields in the formats we parse
            "head\0main",
            "head\nmain",
            "$(whoami)",
            ";rm -rf /",
        ],
    )
    def test_it_refuses_anything_that_is_not_one(self, revision):
        with pytest.raises(SourceUnavailableError):
            ensure_revision(revision)


class TestRunGit:
    def test_it_returns_standard_output(self, repository: Path):
        assert run_git(repository, ["rev-parse", "--is-inside-work-tree"]).strip() == "true"

    def test_a_failing_command_names_what_failed(self, repository: Path):
        with pytest.raises(SourceUnavailableError) as failure:
            run_git(repository, ["rev-parse", "no-such-revision"])
        assert failure.value.context["status"] != 0
        assert "rev-parse" in str(failure.value.context["command"])

    def test_a_directory_that_is_not_a_repository_fails(self, tmp_path: Path):
        with pytest.raises(SourceUnavailableError):
            run_git(tmp_path, ["rev-parse", "--show-toplevel"])

    def test_the_environment_cannot_redirect_it_elsewhere(
        self, repository: Path, tmp_path: Path, monkeypatch
    ):
        """A run inside a git hook inherits GIT_DIR, which would override cwd."""
        other = init(tmp_path / "other")
        commit(other, {"OTHER.md": "elsewhere\n"})
        monkeypatch.setenv("GIT_DIR", str(other / ".git"))
        monkeypatch.setenv("GIT_WORK_TREE", str(other))
        listed = run_git(repository, ["ls-tree", "-r", "--name-only", "HEAD"])
        assert "README.md" in listed
        assert "OTHER.md" not in listed

    def test_a_command_that_hangs_is_abandoned(self, repository: Path, monkeypatch):
        monkeypatch.setattr(subprocess, "run", _raising(subprocess.TimeoutExpired("git", 1)))
        with pytest.raises(SourceUnavailableError) as failure:
            run_git(repository, ["status"])
        assert "in time" in failure.value.message

    def test_an_absent_git_is_reported_as_such(self, repository: Path, monkeypatch):
        monkeypatch.setattr(subprocess, "run", _raising(FileNotFoundError()))
        with pytest.raises(SourceUnavailableError) as failure:
            run_git(repository, ["status"])
        assert "PATH" in failure.value.message


class TestGitCatFile:
    def test_it_returns_the_contents_at_a_revision(self, repository: Path):
        with GitCatFile(repository) as reader:
            assert reader.read("HEAD", "src/client.py") == b"TIMEOUT = 30\n"

    def test_a_path_absent_at_the_revision_is_not_an_error(self, repository: Path):
        with GitCatFile(repository) as reader:
            assert reader.read("HEAD", "src/absent.py") is None

    def test_it_reads_each_revision_of_the_same_path(self, repository: Path):
        base = run_git(repository, ["rev-parse", "HEAD"]).strip()
        head = commit(repository, {"src/client.py": "TIMEOUT = 60\n"})
        with GitCatFile(repository) as reader:
            assert reader.read(base, "src/client.py") == b"TIMEOUT = 30\n"
            assert reader.read(head, "src/client.py") == b"TIMEOUT = 60\n"

    def test_binary_content_survives_the_round_trip(self, repository: Path):
        (repository / "logo.bin").write_bytes(bytes(range(256)))
        commit(repository, {})
        with GitCatFile(repository) as reader:
            assert reader.read("HEAD", "logo.bin") == bytes(range(256))

    def test_a_bad_revision_is_refused_before_it_reaches_git(self, repository: Path):
        with GitCatFile(repository) as reader, pytest.raises(SourceUnavailableError):
            reader.read("--upload-pack=evil", "src/client.py")

    @pytest.mark.parametrize("separator", ["\n", "\r", "\0"])
    def test_a_path_containing_a_line_separator_is_refused(
        self, repository: Path, separator: str
    ):
        """The batch protocol is one request per line; a newline forges a second."""
        with GitCatFile(repository) as reader, pytest.raises(SourceUnavailableError):
            reader.read("HEAD", f"notes{separator}HEAD:src/client.py")

    def test_the_reader_still_works_after_refusing_one(self, repository: Path):
        """The refusal happens before the pipe, so nothing is left misaligned."""
        with GitCatFile(repository) as reader:
            with pytest.raises(SourceUnavailableError):
                reader.read("HEAD", "notes\nHEAD:src/client.py")
            assert reader.read("HEAD", "src/client.py") == b"TIMEOUT = 30\n"

    def test_one_process_serves_every_read(self, repository: Path, monkeypatch):
        """The whole reason this class exists rather than a `git show` per file."""
        spawns = 0
        real = subprocess.Popen

        def counting(*args, **kwargs):
            nonlocal spawns
            spawns += 1
            return real(*args, **kwargs)

        monkeypatch.setattr(subprocess, "Popen", counting)
        with GitCatFile(repository) as reader:
            for _ in range(20):
                reader.read("HEAD", "src/client.py")
        assert spawns == 1

    def test_closing_twice_is_harmless(self, repository: Path):
        reader = GitCatFile(repository)
        reader.read("HEAD", "README.md")
        reader.close()
        reader.close()

    def test_it_restarts_after_being_closed(self, repository: Path):
        reader = GitCatFile(repository)
        assert reader.read("HEAD", "README.md") is not None
        reader.close()
        assert reader.read("HEAD", "README.md") is not None
        reader.close()

    def test_a_reader_that_answers_nothing_reports_it(self, repository: Path, monkeypatch):
        """A process that exited leaves the pipes unframed; there is no recovery."""
        monkeypatch.setattr(subprocess, "Popen", _answering(b""))
        with pytest.raises(SourceUnavailableError) as failure:
            GitCatFile(repository).read("HEAD", "README.md")
        assert "exited unexpectedly" in failure.value.message

    def test_a_truncated_object_is_refused_rather_than_returned(
        self, repository: Path, monkeypatch
    ):
        """Returning a short read would silently misalign every later reply."""
        monkeypatch.setattr(subprocess, "Popen", _answering(b"1234567 blob 100\nfar too short"))
        with pytest.raises(SourceUnavailableError) as failure:
            GitCatFile(repository).read("HEAD", "README.md")
        assert failure.value.context["expected"] == 100

    def test_an_absent_git_is_reported_as_such(self, repository: Path, monkeypatch):
        monkeypatch.setattr(subprocess, "Popen", _raising(FileNotFoundError()))
        with pytest.raises(SourceUnavailableError) as failure:
            GitCatFile(repository).read("HEAD", "README.md")
        assert "PATH" in failure.value.message
