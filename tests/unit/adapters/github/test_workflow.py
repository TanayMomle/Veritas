"""The whole of phase 5, joined up, with no network and no forge.

The end-to-end test is a real repository built by git, the real pipeline, the
real renderers, and a recording double where GitHub would be. Everything between
the webhook bytes and the check run is production code.

The failure tests matter as much as the success one. A worker that crashes and
leaves a check run saying "in progress" forever is worse than one that says why
it stopped, and a check that reports a crash as broken documentation is how a
team learns to ignore the whole thing.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from tests.documents import build_pipeline as build_claims
from tests.fakes import InMemorySourceProvider
from tests.github import (
    SECRET,
    TARGET,
    RecordingGitHubClient,
    commit,
    delivery,
    init,
    pull_request_payload,
)
from veritas.adapters.git import GitSourceProvider
from veritas.adapters.github.checks import CheckConclusion
from veritas.adapters.github.client import ExistingComment
from veritas.adapters.github.events import Accepted, PullRequestTarget
from veritas.adapters.github.publisher import PullRequestPublisher
from veritas.adapters.github.review import ReviewComment, fingerprint_of
from veritas.adapters.github.webhook import WebhookReceiver
from veritas.adapters.github.workflow import PullRequestWorkflow
from veritas.adapters.parsing import PythonAdapter
from veritas.analysis.code import LanguageRegistry, SymbolIndexer
from veritas.analysis.pipeline import AnalysisPipeline
from veritas.analysis.verification import DEFAULT_RULES, RuleRegistry, VerificationEngine
from veritas.core.models import ChangeKind
from veritas.core.ports.source import SourceProvider
from veritas.shared.errors import PublishError, SourceUnavailableError

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

BEFORE = '''\
"""A client."""


def fetch(url, timeout=30):
    """Fetch a resource."""
    return url
'''

AFTER = '''\
"""A client."""


def fetch(url, timeout_s=30):
    """Fetch a resource."""
    return url
'''

GUIDE = """\
# Guide

Call `mypkg.client.fetch(url, timeout=30)` to read a resource.
"""

#: The same guide after the author revised that sentence - and left the stale
#: keyword in it. The claim's own line is therefore inside the diff, which is
#: what a forge requires before it will accept a comment there.
GUIDE_EDITED = """\
# Guide

Call `mypkg.client.fetch(url, timeout=30)` to fetch a resource over HTTP.
"""


def pipeline() -> AnalysisPipeline:
    return AnalysisPipeline(
        indexer=SymbolIndexer(LanguageRegistry.of(PythonAdapter())),
        claims=build_claims(),
        engine=VerificationEngine(registry=RuleRegistry.of(*DEFAULT_RULES)),
    )


@pytest.fixture
def repository(tmp_path: Path):
    """A pull request that renames a parameter and rewrites the sentence too.

    The claim's own line is edited, so the finding has a line *inside a hunk* to
    land on. That is the only case a forge accepts an inline comment for: the
    author revised the documentation and left one thing stale. Where a pull
    request changes code alone the sentence is in a file the diff never
    mentions - ``test_a_pull_request_that_touches_no_documentation`` below - and
    where it edits a different part of the same file the line is in a changed
    file but not a changed hunk, which
    ``test_an_edit_elsewhere_in_the_file_is_not_a_place_to_comment`` covers.
    """
    root = init(tmp_path / "repo")
    base = commit(root, {"src/mypkg/client.py": BEFORE, "docs/guide.md": GUIDE}, "before")
    head = commit(
        root,
        {"src/mypkg/client.py": AFTER, "docs/guide.md": GUIDE_EDITED},
        "after",
    )
    return root, base, head


def workflow(root: Path, client: RecordingGitHubClient) -> PullRequestWorkflow:
    return PullRequestWorkflow(
        pipeline=pipeline(),
        publisher=PullRequestPublisher(client=client),
        providers=lambda target: GitSourceProvider(root, identifier=target.repository),
    )


def target_for(base: str, head: str):
    from dataclasses import replace  # noqa: PLC0415 - local to the helper

    return replace(TARGET, base_sha=base, head_sha=head)


class TestTheWholeWorkflow:
    def test_a_pull_request_becomes_a_check_run_and_a_comment(self, repository):
        root, base, head = repository
        client = RecordingGitHubClient()
        result = workflow(root, client).run(target_for(base, head))

        assert result.succeeded
        assert result.error is None
        # One announcement, one completion.
        assert [item.conclusion for item in client.check_runs] == [
            None,
            CheckConclusion.FAILURE,
        ]
        assert len(client.posted) == 1

    def test_the_comment_names_the_edit_that_broke_the_documentation(self, repository):
        root, base, head = repository
        client = RecordingGitHubClient()
        workflow(root, client).run(target_for(base, head))
        body = client.posted[0].body
        assert "**Reason:**" in body
        assert ChangeKind.PARAMETER_RENAMED.value in body
        assert "timeout_s" in body

    def test_the_comment_lands_on_the_documentation_not_the_code(self, repository):
        root, base, head = repository
        client = RecordingGitHubClient()
        workflow(root, client).run(target_for(base, head))
        assert client.posted[0].path == "docs/guide.md"

    def test_the_comment_carries_a_fingerprint(self, repository):
        root, base, head = repository
        client = RecordingGitHubClient()
        workflow(root, client).run(target_for(base, head))
        assert fingerprint_of(client.posted[0].body) == client.posted[0].fingerprint

    def test_running_it_twice_comments_once(self, repository):
        """A rerequested check suite must not double every comment."""
        root, base, head = repository
        client = RecordingGitHubClient()
        runner = workflow(root, client)
        runner.run(target_for(base, head))
        client.comments = [
            _as_existing(comment) for comment in client.posted
        ]
        second = runner.run(target_for(base, head))
        assert second.published is not None
        assert second.published.posted == ()
        assert len(client.reviews) == 1

    def test_a_pull_request_that_updated_its_documentation_passes(self, tmp_path: Path):
        """The author renamed the parameter and fixed the guide in the same push."""
        root = init(tmp_path / "honest")
        base = commit(root, {"src/mypkg/client.py": BEFORE, "docs/guide.md": GUIDE}, "before")
        head = commit(
            root,
            {
                "src/mypkg/client.py": AFTER,
                "docs/guide.md": GUIDE.replace("timeout=30", "timeout_s=30"),
            },
            "after",
        )
        client = RecordingGitHubClient()
        workflow(root, client).run(target_for(base, head))
        assert client.check_runs[-1].conclusion is CheckConclusion.SUCCESS
        assert client.reviews == []

    def test_the_verdict_rests_on_head_rather_than_on_the_diff(self, repository):
        """Comparing a revision with itself still proves the guide is wrong.

        ``docs/adr/0006-verification-evidence-and-abstention.md`` §1: state
        decides a verdict, a change only explains it. An empty diff is not a
        clean bill of health.
        """
        root, _, head = repository
        client = RecordingGitHubClient()
        workflow(root, client).run(target_for(head, head))
        assert client.check_runs[-1].conclusion is CheckConclusion.FAILURE

    def test_a_pull_request_that_touches_no_documentation_summarises_instead(
        self, tmp_path: Path
    ):
        """The common case, and the honest limit of an inline review comment.

        Code changed, the stale sentence is elsewhere, and GitHub rejects a
        comment on a line outside the diff. The finding is not dropped: it is
        listed in full in the check run, which has no such restriction.
        """
        root = init(tmp_path / "code-only")
        base = commit(root, {"src/mypkg/client.py": BEFORE, "docs/guide.md": GUIDE}, "before")
        head = commit(root, {"src/mypkg/client.py": AFTER}, "after")

        client = RecordingGitHubClient()
        result = workflow(root, client).run(target_for(base, head))

        assert result.published is not None
        assert result.published.posted == ()
        assert len(result.published.summarised) == 1
        assert client.reviews == []
        assert client.check_runs[-1].conclusion is CheckConclusion.FAILURE
        assert "docs/guide.md" in client.check_runs[-1].text

    def test_an_edit_elsewhere_in_the_file_is_not_a_place_to_comment(self, tmp_path: Path):
        """A changed file is not a changed hunk, and a forge rejects the difference.

        Bounding by path alone would post here, the forge would answer 422, and
        it rejects the *whole* review - so every other comment would be lost too.
        """
        root = init(tmp_path / "far-apart")
        guide = f"{GUIDE}\n" + "Filler.\n" * 40
        base = commit(root, {"src/mypkg/client.py": BEFORE, "docs/guide.md": guide}, "before")
        head = commit(
            root,
            {"src/mypkg/client.py": AFTER, "docs/guide.md": f"{guide}\nAppended at the end.\n"},
            "after",
        )

        client = RecordingGitHubClient()
        result = workflow(root, client).run(target_for(base, head))

        assert result.published is not None
        assert result.published.posted == ()
        assert len(result.published.summarised) == 1
        assert client.reviews == []


class TestCost:
    def test_the_cost_does_not_grow_with_the_repository(self, tmp_path: Path, monkeypatch):
        """The whole reason `cat-file --batch` exists rather than `git show`.

        A regression here is invisible in every other test and makes an analysis
        of a real repository unusably slow, because process creation would then
        dominate the run.
        """
        small, large = (
            _processes_for(self.repository(tmp_path / f"size-{files}", files), monkeypatch)
            for files in (2, 40)
        )
        assert small == large, f"cost grew with the repository: {small} then {large}"
        # Asserted as the exact list, so a fourth enumeration or a second diff
        # has to be argued rather than absorbed into a number nobody reads.
        assert small == [
            "rev-parse",  # finding the working root
            "ls-tree",  # the head symbol table
            "cat-file",  # every blob at both revisions, through this one process
            "ls-tree",  # the base symbol table
            "ls-tree",  # the documents, at head
            "diff",  # the lines a comment may land on
        ]

    def repository(self, root: Path, files: int) -> tuple[Path, str, str]:
        """Return a repository of ``files`` modules with one broken guide."""
        init(root)
        contents = {f"src/mypkg/mod{index}.py": f"VALUE = {index}\n" for index in range(files)}
        base = commit(root, {**contents, "src/mypkg/client.py": BEFORE, "docs/guide.md": GUIDE})
        head = commit(root, {"src/mypkg/client.py": AFTER, "docs/guide.md": GUIDE_EDITED})
        return root, base, head


def _processes_for(repository: tuple[Path, str, str], monkeypatch) -> list[str]:
    """Return the git sub-command of every process one workflow run spawns.

    Only ``Popen`` is counted, and deliberately: ``subprocess.run`` is a wrapper
    that creates exactly one ``Popen``, so counting both reports every command
    twice - which is a way to convince yourself the cost is worse than it is.
    """
    root, base, head = repository
    spawned: list[str] = []
    real_popen = subprocess.Popen

    def counted(command, *args, **kwargs):
        spawned.append(_subcommand(command))
        return real_popen(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", counted)
    try:
        workflow(root, RecordingGitHubClient()).run(target_for(base, head))
    finally:
        monkeypatch.setattr(subprocess, "Popen", real_popen)
    return spawned


def _subcommand(command: object) -> str:
    """Return the git sub-command in an argument vector, skipping ``-c key=value``."""
    arguments = list(command) if isinstance(command, list | tuple) else [command]
    words = [str(item) for item in arguments][1:]
    while words and words[0].startswith("-"):
        words = words[2:] if words[0] == "-c" else words[1:]
    return words[0] if words else ""


class TestFromTheWebhook:
    def test_a_signed_delivery_reaches_an_analysis(self, repository):
        root, base, head = repository
        payload = pull_request_payload()
        pull_request = payload["pull_request"]
        assert isinstance(pull_request, dict)
        payload["pull_request"] = {
            **pull_request,
            "base": {"sha": base},
            "head": {"sha": head},
        }
        headers, body = delivery(payload)

        received = WebhookReceiver(secret=SECRET).receive(headers, body)
        assert isinstance(received, Accepted)

        client = RecordingGitHubClient()
        result = workflow(root, client).run(received.target)
        assert result.succeeded
        assert client.check_runs[-1].conclusion is CheckConclusion.FAILURE


def _refusing_provider(target: PullRequestTarget) -> SourceProvider:
    """A factory that cannot open the repository.

    Raises:
        SourceUnavailableError: Always.
    """
    del target
    raise SourceUnavailableError("git is not installed or not on PATH")


class TestFailure:
    def test_a_repository_that_cannot_be_read_cancels_the_check(self, repository):
        _, base, head = repository
        client = RecordingGitHubClient()
        runner = PullRequestWorkflow(
            pipeline=pipeline(),
            publisher=PullRequestPublisher(client=client),
            providers=_refusing_provider,
        )
        result = runner.run(target_for(base, head))

        assert not result.succeeded
        assert result.error is not None
        assert client.completed[-1][1].conclusion is CheckConclusion.CANCELLED
        assert "git is not installed" in client.completed[-1][1].summary

    def test_a_crash_is_never_reported_as_broken_documentation(self, repository):
        _, base, head = repository
        client = RecordingGitHubClient()
        runner = PullRequestWorkflow(
            pipeline=pipeline(),
            publisher=PullRequestPublisher(client=client),
            providers=_refusing_provider,
        )
        runner.run(target_for(base, head))
        conclusions = {item.conclusion for _, item in client.completed}
        assert CheckConclusion.FAILURE not in conclusions

    def test_a_forge_that_refuses_the_first_call_is_not_swallowed(self, repository):
        root, base, head = repository

        class Refusing(RecordingGitHubClient):
            def create_check_run(self, target, request):
                del target, request
                raise PublishError("the app is not installed here")

        with pytest.raises(PublishError):
            workflow(root, Refusing()).run(target_for(base, head))

    def test_a_failure_that_cannot_be_reported_does_not_replace_the_first_one(
        self, repository
    ):
        """The check run already says "in progress"; a crash here helps nobody."""
        _, base, head = repository

        class RefusingToAmend(RecordingGitHubClient):
            def update_check_run(self, target, check_run_id, request):
                del target, check_run_id, request
                raise PublishError("the token expired")

        client = RefusingToAmend()
        result = PullRequestWorkflow(
            pipeline=pipeline(),
            publisher=PullRequestPublisher(client=client),
            providers=_refusing_provider,
        ).run(target_for(base, head))

        assert not result.succeeded
        assert result.error is not None
        assert "git is not installed" in result.error

    def test_a_diff_that_cannot_be_determined_summarises_instead_of_failing(self, repository):
        root, base, head = repository

        class NoDiff(GitSourceProvider):
            def changed_lines(self, base_revision, head_revision):
                del base_revision, head_revision
                raise SourceUnavailableError("no diff available")

        client = RecordingGitHubClient()
        runner = PullRequestWorkflow(
            pipeline=pipeline(),
            publisher=PullRequestPublisher(client=client),
            providers=lambda target: NoDiff(root, identifier=target.repository),
        )
        result = runner.run(target_for(base, head))

        assert result.succeeded
        assert result.published is not None
        assert result.published.posted == ()
        assert result.published.summarised

    def test_a_provider_holding_a_process_is_released(self, repository):
        root, base, head = repository
        opened: list[GitSourceProvider] = []

        def remembering(target):
            provider = GitSourceProvider(root, identifier=target.repository)
            opened.append(provider)
            return provider

        client = RecordingGitHubClient()
        PullRequestWorkflow(
            pipeline=pipeline(),
            publisher=PullRequestPublisher(client=client),
            providers=remembering,
        ).run(target_for(base, head))

        # A closed reader starts a fresh process rather than reusing a dead one,
        # so the observable fact is that nothing was left running.
        assert len(opened) == 1
        assert opened[0]._objects._process is None

    def test_a_provider_with_no_close_is_not_demanded_to_have_one(self):
        """``SourceProvider`` says nothing about lifetime, and it should not."""
        provider = InMemorySourceProvider(
            {
                "base": {"src/mypkg/client.py": BEFORE, "docs/guide.md": GUIDE},
                "head": {"src/mypkg/client.py": AFTER, "docs/guide.md": GUIDE},
            },
            identifier="acme/widgets",
        )
        assert not hasattr(provider, "close")

        client = RecordingGitHubClient()
        result = PullRequestWorkflow(
            pipeline=pipeline(),
            publisher=PullRequestPublisher(client=client),
            providers=lambda _: provider,
        ).run(target_for("base", "head"))
        assert result.succeeded


def _as_existing(comment: ReviewComment) -> ExistingComment:
    """Return what the forge would hold after ``comment`` was posted."""
    return ExistingComment(identifier=1, body=comment.body, path=comment.path)
