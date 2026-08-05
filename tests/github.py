"""Helpers for the phase 5 tests: a real repository, and a forge that is not.

Two doubles with opposite philosophies, and both are deliberate.

:func:`commit` builds an **actual git repository** in a temporary directory. The
git adapter's whole job is to be right about git's output formats, and a fake
that returns what the adapter expects would test the fake. Nothing is asserted
against a hand-written ``ls-tree`` transcript here.

:class:`RecordingGitHubClient` is a **complete fake**, because the opposite is
true one layer out: what matters about the publisher is which calls it makes and
in what order, and a real forge would make that untestable rather than more
convincing.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from veritas.adapters.github.checks import CheckRunRequest
from veritas.adapters.github.client import ExistingComment
from veritas.adapters.github.events import PullRequestTarget
from veritas.adapters.github.review import ReviewComment, marker_for
from veritas.adapters.github.webhook import EVENT_HEADER, SIGNATURE_HEADER, signature_for
from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.core.models import (
    AnalysisReport,
    AnalysisStats,
    AnalysisTarget,
    ChangeKind,
    Claim,
    ClaimKind,
    Evidence,
    Finding,
    SemanticChange,
    Severity,
    SourceLocation,
    Verdict,
)

SECRET = "a-webhook-secret"  # noqa: S105 - a fixture value, not a credential

TARGET = PullRequestTarget(
    repository="acme/widgets",
    number=42,
    base_sha="a" * 40,
    head_sha="b" * 40,
    installation_id=7,
)

GOLDEN_ROOT = Path(__file__).resolve().parent / "fixtures" / "github"

COMMENT_SNAPSHOT = "comment.md"
CHECK_RUN_SNAPSHOT = "check_run.md"

#: The instant the snapshot outcome is stamped with. Fixed so the check run's
#: duration renders identically on every machine.
FROZEN_START = datetime(2026, 8, 5, 9, 0, 0, tzinfo=UTC)
FROZEN_END = datetime(2026, 8, 5, 9, 0, 1, tzinfo=UTC)


def read_snapshot(name: str) -> str:
    """Return a recorded rendering."""
    return (GOLDEN_ROOT / name).read_text(encoding="utf-8")


def write_snapshot(name: str, content: str) -> None:
    """Overwrite a recorded rendering. Used only by the regenerator.

    Newlines are written literally for the reason ``tests.golden`` gives:
    development happens on Windows and CI runs on Linux.
    """
    GOLDEN_ROOT.mkdir(parents=True, exist_ok=True)
    (GOLDEN_ROOT / name).write_text(content, encoding="utf-8", newline="\n")


def renamed_parameter() -> Finding:
    """Return the break the README leads with, complete with its cause.

    A documented keyword argument, the signature that contradicts it, and the
    rename that explains the contradiction - which is only reachable because a
    pull request has two revisions. This is the finding the snapshots pin.
    """
    return Finding(
        claim=Claim(
            kind=ClaimKind.PARAMETER_EXISTS,
            subject="mypkg.client.Client.fetch",
            location=SourceLocation.at("docs/guide.md", 42),
            raw_text="client.fetch(url, timeout=30)",
            target="timeout",
        ),
        verdict=Verdict.VERIFIED_BROKEN,
        severity=Severity.HIGH,
        rule_id="V001-signature-mismatch",
        message="Parameter timeout of mypkg.client.Client.fetch was renamed to timeout_s.",
        evidence=(
            Evidence(
                summary="the declared signature",
                location=SourceLocation.at("src/mypkg/client.py", 88),
                expected="timeout=30",
                actual="timeout_s=60",
            ),
        ),
        changes=(
            SemanticChange(
                kind=ChangeKind.PARAMETER_RENAMED,
                qualified_name="mypkg.client.Client.fetch",
                location=SourceLocation.at("src/mypkg/client.py", 88),
                target="timeout",
                before="timeout",
                after="timeout_s",
            ),
        ),
    )


def removed_constant() -> Finding:
    """Return a break in a file outside the diff, for the summary section."""
    return Finding(
        claim=Claim(
            kind=ClaimKind.CONSTANT_VALUE,
            subject="mypkg.client.TIMEOUT",
            location=SourceLocation.at("README.md", 7),
            raw_text="The default timeout is 30 seconds.",
            asserted_value="30",
        ),
        verdict=Verdict.VERIFIED_BROKEN,
        severity=Severity.MEDIUM,
        rule_id="V005-constant-mismatch",
        message="mypkg.client.TIMEOUT is bound to 60, not 30.",
        evidence=(
            Evidence(
                summary="the bound value",
                location=SourceLocation.at("src/mypkg/client.py", 3),
                expected="30",
                actual="60",
            ),
        ),
    )


def golden_outcome() -> AnalysisOutcome:
    """Return the outcome the check-run snapshot is rendered from."""
    return AnalysisOutcome(
        report=AnalysisReport.build(
            target=AnalysisTarget(
                repository="acme/widgets",
                head_revision="b" * 7,
                base_revision="a" * 7,
            ),
            started_at=FROZEN_START,
            finished_at=FROZEN_END,
            findings=(renamed_parameter(), removed_constant()),
            stats=AnalysisStats(
                files_scanned=12,
                files_skipped=1,
                parse_failures=1,
                symbols_indexed=84,
                documents_scanned=19,
                claims_extracted=37,
            ),
        ),
        diagnostics=(
            Diagnostic(
                code=DiagnosticCode.PARSE_FAILED,
                message="File contains a syntax error and was not indexed",
                location=SourceLocation.at("src/mypkg/broken.py", 4),
                subject="src/mypkg/broken.py",
            ),
            Diagnostic(
                code=DiagnosticCode.BASE_REVISION_DEGRADED,
                message=(
                    "The base revision was indexed with 1 diagnostic; "
                    "changes explaining a finding may be missing"
                ),
                subject="a" * 7,
            ),
        ),
    )


def git(root: Path, *arguments: str) -> str:
    """Run a git command in ``root`` and return its output.

    Raises:
        AssertionError: If git failed. A test repository that cannot be built is
            a broken test, not a finding.
    """
    completed = subprocess.run(  # noqa: S603 - a test fixture, fixed argv
        ["git", *arguments],  # noqa: S607 - via PATH, exactly as the adapter does
        cwd=root,
        capture_output=True,
        check=False,
        text=True,
    )
    assert completed.returncode == 0, f"git {' '.join(arguments)} failed: {completed.stderr}"
    return completed.stdout


def init(root: Path) -> Path:
    """Initialise a repository at ``root`` with an identity and no signing.

    Every setting is local to this repository, so a developer's global git
    configuration - a signing key, a default branch name, an autocrlf setting -
    cannot change what a test sees.
    """
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "--initial-branch=main")
    git(root, "config", "user.email", "tests@veritas.invalid")
    git(root, "config", "user.name", "Veritas Tests")
    git(root, "config", "commit.gpgsign", "false")
    git(root, "config", "core.autocrlf", "false")
    return root


def commit(root: Path, files: Mapping[str, str | None], message: str = "change") -> str:
    """Write ``files``, commit them, and return the resulting commit sha.

    A value of ``None`` deletes the file, which is how a test builds the
    revision pair where a symbol went away.
    """
    for name, content in files.items():
        path = root / name
        if content is None:
            path.unlink(missing_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    git(root, "add", "--all")
    git(root, "commit", "--allow-empty", "-m", message)
    return git(root, "rev-parse", "HEAD").strip()


@dataclass
class RecordingGitHubClient:
    """A forge that records instead of calling one.

    Attributes:
        comments: What ``list_review_comments`` will return. Set by a test that
            is about idempotency.
        check_runs: Every check run request, in order.
        reviews: Every review posted, as ``(body, comments)``.
        updates: Every comment edit, as ``(comment id, body)``.
        completed: Every check run amendment, as ``(id, request)``.
        next_check_run_id: The id handed out by the next creation.
    """

    comments: list[ExistingComment] = field(default_factory=list)
    check_runs: list[CheckRunRequest] = field(default_factory=list)
    reviews: list[tuple[str, tuple[ReviewComment, ...]]] = field(default_factory=list)
    updates: list[tuple[int, str]] = field(default_factory=list)
    completed: list[tuple[int, CheckRunRequest]] = field(default_factory=list)
    next_check_run_id: int = 100

    def create_check_run(self, target: PullRequestTarget, request: CheckRunRequest) -> int:
        del target
        self.check_runs.append(request)
        self.next_check_run_id += 1
        return self.next_check_run_id

    def update_check_run(
        self, target: PullRequestTarget, check_run_id: int, request: CheckRunRequest
    ) -> None:
        del target
        self.completed.append((check_run_id, request))

    def list_review_comments(self, target: PullRequestTarget) -> tuple[ExistingComment, ...]:
        del target
        return tuple(self.comments)

    def create_review_comments(
        self, target: PullRequestTarget, comments: Sequence[ReviewComment], body: str
    ) -> None:
        del target
        self.reviews.append((body, tuple(comments)))

    def update_review_comment(
        self, target: PullRequestTarget, comment_id: int, body: str
    ) -> None:
        del target
        self.updates.append((comment_id, body))

    @property
    def posted(self) -> tuple[ReviewComment, ...]:
        """Every comment posted across every review."""
        return tuple(comment for _, comments in self.reviews for comment in comments)


def veritas_comment(fingerprint: str, *, identifier: int = 1, body: str = "") -> ExistingComment:
    """Return an existing comment that carries a Veritas marker."""
    return ExistingComment(
        identifier=identifier,
        body=f"{body or 'a previous finding'}\n\n{marker_for(fingerprint)}",
        path="docs/guide.md",
    )


def human_comment(identifier: int = 900, body: str = "Looks fine to me.") -> ExistingComment:
    """Return an existing comment written by a person, with no marker."""
    return ExistingComment(identifier=identifier, body=body, path="docs/guide.md")


def delivery(
    payload: Mapping[str, object],
    *,
    event: str = "pull_request",
    secret: str = SECRET,
    sign: bool = True,
) -> tuple[dict[str, str], bytes]:
    """Return the headers and body of one webhook delivery.

    The body is serialised once and signed as those exact bytes, which is the
    property the receiver relies on and the reason it never re-encodes.
    """
    body = json.dumps(payload).encode("utf-8")
    headers = {EVENT_HEADER: event}
    if sign:
        headers[SIGNATURE_HEADER] = signature_for(secret, body)
    return headers, body


def pull_request_payload(
    *,
    action: str = "synchronize",
    draft: bool = False,
    state: str = "open",
    number: int = 42,
    repository: str = "acme/widgets",
) -> dict[str, object]:
    """Return a ``pull_request`` payload with only the fields Veritas reads."""
    return {
        "action": action,
        "repository": {"full_name": repository},
        "installation": {"id": 7},
        "pull_request": {
            "number": number,
            "draft": draft,
            "state": state,
            "base": {"sha": "a" * 40},
            "head": {"sha": "b" * 40},
        },
    }
