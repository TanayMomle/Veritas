"""The whole of phase 5, in one object: a pull request in, a review out.

Five steps and no judgement:

1. announce a check run, so a reviewer sees work starting rather than silence;
2. obtain the two revisions through a :class:`~veritas.core.ports.SourceProvider`;
3. **run** :class:`~veritas.analysis.pipeline.AnalysisPipeline` - not
   reimplement it. The workflow calls ``pipeline.run`` exactly once and does not
   index, diff, extract or verify anything itself. That is asserted by
   ``tests/test_architecture.py``, because the property is the point: every
   surface Veritas has runs one sequence, and none of them re-derives a finding;
4. bound the review surface with ``changed_paths``, which decides where a
   comment may land and never what a comment says;
5. publish.

**Failure is reported as a failure to analyse, not as broken documentation.**
Anything that escapes step 2, 3 or 4 completes the check run as ``cancelled``
with the reason attached. A check that says "documentation is wrong" when it
means "I could not read the repository" is how a team learns to ignore it, and
the two have different owners and different fixes - the same distinction the exit
codes make (``docs/adr/0007-cli-report-surface.md``).

The provider is supplied by a factory rather than constructed here. Obtaining a
checkout is an operational concern with credentials in it, and keeping it outside
means this object - and the test that exercises it end to end - needs no network.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from veritas.adapters.github.events import PullRequestTarget
from veritas.adapters.github.publisher import PublishOutcome, PullRequestPublisher
from veritas.adapters.github.review import CommentSurface
from veritas.analysis.pipeline import AnalysisPipeline, ProgressObserver
from veritas.core.ports.source import SourceProvider
from veritas.shared.errors import PublishError, VeritasError
from veritas.shared.logging import get_logger

__all__ = ["ProviderFactory", "PullRequestWorkflow", "WorkflowResult"]

_LOG = get_logger(__name__)

#: How the workflow obtains read access to a repository for one pull request.
#: A callable rather than a port: it is a factory for something the core already
#: has a port for, and adding a second interface to build the first is ceremony.
ProviderFactory = Callable[[PullRequestTarget], SourceProvider]


@dataclass(frozen=True, slots=True)
class WorkflowResult:
    """What one delivery produced.

    Attributes:
        target: The pull request that was analysed.
        published: What delivery did, or ``None`` if the analysis never got
            there.
        error: Why it did not, or ``None`` on success. Never both this and
            ``published``.
    """

    target: PullRequestTarget
    published: PublishOutcome | None = None
    error: str | None = None

    @property
    def succeeded(self) -> bool:
        """Whether the pull request was analysed and reported on."""
        return self.published is not None


@dataclass(frozen=True, slots=True)
class PullRequestWorkflow:
    """Runs one analysis for one pull request and publishes it.

    Attributes:
        pipeline: The engine. Called, never reimplemented.
        publisher: Where the result goes.
        providers: How a repository is opened for a target.
        prefixes: Optional path prefixes restricting the analysis.
    """

    pipeline: AnalysisPipeline
    publisher: PullRequestPublisher
    providers: ProviderFactory
    prefixes: tuple[str, ...] = field(default=())

    def run(
        self, target: PullRequestTarget, *, observer: ProgressObserver | None = None
    ) -> WorkflowResult:
        """Analyse ``target`` and publish the result.

        Never raises for an analysis failure: the failure is the check run's
        content. A :class:`~veritas.shared.errors.PublishError` from the
        *reporting* of a failure is allowed to escape, because at that point
        there is nowhere left to report anything.

        Raises:
            PublishError: If the forge could not be told anything at all.
        """
        check_run_id: int | None = None
        try:
            check_run_id = self.publisher.start(target)
            return WorkflowResult(target=target, published=self._analyse(target, observer))
        except VeritasError as error:
            _LOG.warning(
                "pull request analysis failed",
                extra={"pull_request": str(target), "reason": error.message},
            )
            self._report_failure(target, error, check_run_id)
            return WorkflowResult(target=target, error=error.message)

    def _analyse(
        self, target: PullRequestTarget, observer: ProgressObserver | None
    ) -> PublishOutcome:
        """Run the pipeline over both revisions and publish what it returned.

        Raises:
            VeritasError: If the repository could not be read or published to.
        """
        provider = self.providers(target)
        try:
            outcome = self.pipeline.run(
                provider,
                target.head_sha,
                base_revision=target.base_sha,
                prefixes=self.prefixes,
                observer=observer,
            )
            surface = _surface(provider, target)
        finally:
            _close(provider)
        return self.publisher.publish(target, outcome, surface=surface)

    def _report_failure(
        self, target: PullRequestTarget, error: VeritasError, check_run_id: int | None
    ) -> None:
        """Complete the check run with why the analysis stopped.

        Raises:
            PublishError: If the failure itself could not be reported and no
                check run was ever created. Where one was, the failure to update
                it is swallowed: the run already says "in progress", and raising
                would replace a stale check with a crashed worker.
        """
        try:
            self.publisher.fail(target, error.message, check_run_id=check_run_id)
        except PublishError:
            if check_run_id is None:
                raise
            _LOG.error(
                "could not report the analysis failure",
                extra={"pull_request": str(target), "check_run": check_run_id},
            )


def _surface(provider: SourceProvider, target: PullRequestTarget) -> CommentSurface | None:
    """Return the lines this pull request touched, or ``None`` if unknowable.

    Bounds where a comment may be placed, never what one says. Line granularity
    rather than file granularity because a forge rejects a comment outside a
    hunk and rejects the entire review over one - a stale sentence on line 5 of a
    guide whose line 100 was edited is in a changed file and not in a changed
    hunk.

    ``changed_lines`` is not on :class:`~veritas.core.ports.SourceProvider`: the
    port is three read-only methods and answering this needs a diff format, not
    just a diff. A provider that cannot answer is not a failed analysis - the
    report is already complete, and every finding simply goes to the check-run
    summary instead of to a line.
    """
    reader = getattr(provider, "changed_lines", None)
    if not callable(reader):
        return None
    try:
        surface: CommentSurface = reader(target.base_sha, target.head_sha)
    except VeritasError as error:
        _LOG.warning(
            "the diff could not be determined; findings will be summarised",
            extra={"pull_request": str(target), "reason": error.message},
        )
        return None
    return surface


def _close(provider: SourceProvider) -> None:
    """Release a provider that holds a resource, if it does.

    ``SourceProvider`` is three read-only methods and says nothing about
    lifetime, which is right - an in-memory fixture has nothing to release. The
    git adapter holds a subprocess, so the capability is checked for rather than
    demanded of the port.
    """
    closer = getattr(provider, "close", None)
    if callable(closer):
        closer()
