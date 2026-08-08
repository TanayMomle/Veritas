"""Delivering a report to a pull request, without becoming a bot people mute.

Two rules decide everything here.

**Only comments carrying a Veritas fingerprint marker are ever touched.** A
comment with no marker was written by a human, and there is no circumstance in
which this code edits or deletes one. Authorship is decided by the marker rather
than by the author login because an App token and a user's token can both post
under an account, and the body is the only evidence that survives a token
change.

**A finding is commented on once.** ``Finding.fingerprint`` excludes line
numbers, so the same claim after a rebase, an unrelated edit above it, or a
force-push is the same fingerprint. A push that changes nothing about a finding
therefore produces no comment at all - which is the property
:meth:`~veritas.core.ports.reporting.ReportPublisher.publish` demands and the
difference between a checker and noise.

The consequence is that the second run of an unchanged finding is *silent*, not
updated. Updating would move the comment to the top of the conversation for a
fact the reviewer has already seen. Where the text genuinely changed - the same
claim, a different explanation, because the author edited the code again - the
existing comment is edited in place.

**This is not a `ReportPublisher`.** That port takes an ``AnalysisReport``, and a
report carries no diagnostics (``docs/adr/0007-cli-report-surface.md``). A check
run that omits "three files failed to parse" reports a clean bill of health over
a repository that was never read, which is the one failure mode this project
exists to stop. So the publisher takes an ``AnalysisOutcome``, the frozen port is
left alone, and the gap is recorded in the progress register.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from veritas.adapters.github.checks import CheckRunRenderer, CheckRunRequest
from veritas.adapters.github.client import ExistingComment, GitHubClient
from veritas.adapters.github.events import PullRequestTarget
from veritas.adapters.github.review import (
    CommentSurface,
    ReviewComment,
    ReviewRenderer,
    fingerprint_of,
    reachable_line,
)
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.core.models.findings import Finding

__all__ = ["PublishOutcome", "PullRequestPublisher"]


@dataclass(frozen=True, slots=True)
class PublishOutcome:
    """What delivery actually did. Returned so a caller can log or assert it.

    Attributes:
        check_run_id: The check run that was created.
        posted: Fingerprints commented on for the first time.
        updated: Fingerprints whose existing comment was edited.
        unchanged: Fingerprints already present with the same text, left alone.
        summarised: Findings that had no line in the diff to attach to and were
            listed in the check run instead.
    """

    check_run_id: int
    posted: tuple[str, ...] = ()
    updated: tuple[str, ...] = ()
    unchanged: tuple[str, ...] = ()
    summarised: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PullRequestPublisher:
    """Publishes one analysis to one pull request.

    Attributes:
        client: The forge.
        review: Renders findings as comments.
        checks: Renders the check run.
    """

    client: GitHubClient
    review: ReviewRenderer = field(default_factory=ReviewRenderer)
    checks: CheckRunRenderer = field(default_factory=CheckRunRenderer)
    identity: str = ""

    def publish(
        self,
        target: PullRequestTarget,
        outcome: AnalysisOutcome,
        *,
        surface: CommentSurface | None = None,
    ) -> PublishOutcome:
        """Deliver ``outcome`` to ``target``.

        Args:
            target: The pull request.
            outcome: The report and everything that could not be analysed.
            surface: Which lines of which files this pull request touched. A
                forge rejects a review comment outside them - and rejects the
                whole review over one - so findings elsewhere go to the
                check-run summary rather than being dropped. ``None`` means the
                diff could not be determined, and everything is summarised.

        Raises:
            PublishError: If the forge rejected any call. Partial delivery is
                possible and deliberate: a failure after the comments have
                landed must not be retried into duplicates, and the check run is
                what a merge gate reads.
        """
        inline, elsewhere = _partition(outcome.report.actionable, surface)

        posted, updated, unchanged = self._deliver(
            target, self.review.comments(inline, surface=surface)
        )
        request = self.checks.completed(outcome, target.head_sha, uncommented=elsewhere)
        return PublishOutcome(
            check_run_id=self._check_run(target, request),
            posted=posted,
            updated=updated,
            unchanged=unchanged,
            summarised=tuple(finding.fingerprint for finding in elsewhere),
        )

    def start(self, target: PullRequestTarget) -> int:
        """Announce that an analysis has begun, and return the check run id.

        Raises:
            PublishError: If the forge rejected it.
        """
        return self.client.create_check_run(target, self.checks.in_progress(target.head_sha))

    def fail(self, target: PullRequestTarget, reason: str, *, check_run_id: int | None) -> None:
        """Record that the analysis did not finish.

        Raises:
            PublishError: If the forge rejected it.
        """
        request = self.checks.failed(target.head_sha, reason)
        if check_run_id is None:
            self.client.create_check_run(target, request)
            return
        self.client.update_check_run(target, check_run_id, request)

    def _check_run(self, target: PullRequestTarget, request: CheckRunRequest) -> int:
        """Create the finished check run and return its id."""
        return self.client.create_check_run(target, request)

    def _deliver(
        self, target: PullRequestTarget, comments: Sequence[ReviewComment]
    ) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
        """Post what is new, edit what changed, and leave everything else alone.

        Raises:
            PublishError: If the forge rejected a call.
        """
        if not comments:
            return ((), (), ())
        existing = _ours(self.client.list_review_comments(target), self.identity)

        fresh: list[ReviewComment] = []
        updated: list[str] = []
        unchanged: list[str] = []
        for comment in comments:
            previous = existing.get(comment.fingerprint)
            if previous is None:
                fresh.append(comment)
            elif previous.body == comment.body:
                unchanged.append(comment.fingerprint)
            else:
                self.client.update_review_comment(target, previous.identifier, comment.body)
                updated.append(comment.fingerprint)

        if fresh:
            self.client.create_review_comments(target, fresh, _review_body(len(fresh)))
        return (
            tuple(comment.fingerprint for comment in fresh),
            tuple(updated),
            tuple(unchanged),
        )


def _ours(comments: Sequence[ExistingComment], identity: str = "") -> dict[str, ExistingComment]:
    """Return the Veritas comments among ``comments``, keyed by fingerprint.

    Everything without a marker is dropped here and is therefore invisible to
    every decision below - which is how "never modify a human's comment" is
    enforced by construction rather than by remembering to check.

    **A marker alone is not proof of authorship.** ``Finding.fingerprint`` is a
    digest of the rule id and the claim's own text, so the author of a pull
    request - who wrote both the documentation and the code - can compute it
    offline and post a comment carrying the marker before Veritas runs. Without
    a second signal that comment is indistinguishable from one of ours: the
    finding is treated as already reported and no comment is posted for it, and
    a body that differs is *edited*, which means writing over a human's comment.

    ``identity`` is that second signal - the login Veritas posts as. When it is
    set, a marker is honoured only on a comment that login actually wrote, and
    a forged one is ignored: the finding is commented on normally. When it is
    empty the pre-1.0.1 behaviour is kept, because refusing every unattributable
    marker would make an unconfigured deployment comment again on every push;
    that residual is recorded in the debt register.

    A fingerprint seen twice keeps the first occurrence. Duplicates should not
    exist; if they do, editing only one of them is better than editing both into
    identical text and worse than nothing else available.
    """
    found: dict[str, ExistingComment] = {}
    for comment in comments:
        if identity and comment.author != identity:
            continue
        fingerprint = fingerprint_of(comment.body)
        if fingerprint is not None:
            found.setdefault(fingerprint, comment)
    return found


def _partition(
    findings: Sequence[Finding], surface: CommentSurface | None
) -> tuple[tuple[Finding, ...], tuple[Finding, ...]]:
    """Split findings into those a comment can reach and those it cannot.

    ``None`` or an empty surface means the diff could not be determined.
    Everything then goes to the summary rather than being posted blind: a forge
    rejects a comment outside the diff, and one rejection fails the whole review.
    """
    if not surface:
        return ((), tuple(findings))
    inline = tuple(
        finding for finding in findings if reachable_line(finding, surface) is not None
    )
    elsewhere = tuple(
        finding for finding in findings if reachable_line(finding, surface) is None
    )
    return inline, elsewhere


def _review_body(count: int) -> str:
    """Return the review's own text, which introduces the comments and no more."""
    return (
        f"Veritas found {count} documentation claim{'' if count == 1 else 's'} "
        f"contradicted by this pull request."
    )
