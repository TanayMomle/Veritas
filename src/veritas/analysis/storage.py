"""Port: keeping what one analysis produced.

:class:`~veritas.core.ports.reporting.ReportStore` was meant to be this port and
cannot be. It takes an :class:`~veritas.core.models.analysis.AnalysisReport`, and
a report has no channel for a :class:`~veritas.analysis.diagnostics.Diagnostic` -
``Diagnostic`` belongs to this layer, ``AnalysisReport`` to :mod:`veritas.core`,
and the dependency rule forbids the import that would join them
(``docs/adr/0007-cli-report-surface.md`` §1). A dashboard built on stored reports
alone would show *no findings* for a repository where forty files failed to
parse, which is the single failure ``Diagnostic`` exists to prevent.

So the port that persistence actually needs lives here, beside the
:class:`~veritas.analysis.pipeline.AnalysisOutcome` it takes. The precedent is
exact: :class:`~veritas.adapters.github.publisher.PullRequestPublisher`
deliberately does not implement ``ReportPublisher`` for the same reason, and
:class:`~veritas.analysis.pipeline.ProgressObserver` is already a seam this layer
owns rather than the core. ``ReportStore`` is left untouched and superseded -
``docs/adr/0009-dashboard-and-persistence.md``.

**Nothing here is denormalised.** A stored analysis is its outcome; every
counter a dashboard shows is derived from it on the way out
(:class:`AnalysisSummary`). An implementation may index whatever columns it needs
to order and filter rows, but a count it stored separately could disagree with
the report it was stored beside, and a dashboard whose totals contradict its own
detail page is worse than one that is slow.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from veritas.analysis.diagnostics import Diagnostic
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.core.models.analysis import AnalysisStats, AnalysisTarget
from veritas.core.models.findings import Finding, Severity, Verdict
from veritas.shared.errors import DomainValidationError
from veritas.shared.text import stable_fingerprint

__all__ = [
    "ANALYSIS_ID_LENGTH",
    "AnalysisSummary",
    "OutcomeStore",
    "Page",
    "RepositorySummary",
    "StoredAnalysis",
    "analysis_id_for",
    "deduplication_key",
    "instant_key",
]

#: Long enough that two analyses of the same repository within one clock tick
#: cannot collide in practice, short enough to read in a URL.
ANALYSIS_ID_LENGTH: Final = 24


def analysis_id_for(target: AnalysisTarget, started_at: datetime) -> str:
    """Return the identifier a run is stored and addressed under.

    Derived from what was analysed and when, rather than allocated by the store.
    Two consequences are worth the derivation: an identifier is stable if the
    same run is imported into a second store, and no surrogate key from a
    database table reaches a URL.
    """
    return stable_fingerprint(
        (
            target.repository,
            target.head_revision or "",
            target.base_revision or "",
            started_at.isoformat(),
        ),
        length=ANALYSIS_ID_LENGTH,
    )


def instant_key(moment: datetime) -> str:
    """Return the text an implementation orders analyses by.

    Part of the port's contract rather than an implementation detail: two stores
    that sort "newest first" differently would paginate differently, and a
    conformance suite that ran against both would still pass. Normalising to UTC
    is what makes a text comparison correct - ``…T00:00:00+05:30`` sorts *after*
    ``…T00:00:00+00:00`` as text and *before* it in time.
    """
    return moment.astimezone(UTC).isoformat()


def deduplication_key(target: AnalysisTarget) -> str:
    """Return the key under which a repeated request for ``target`` is one run.

    Only meaningful for a *reproducible* target. Analysing a working tree twice
    can legitimately produce two different answers, so a caller must not offer a
    key for one - see :meth:`OutcomeStore.save`.
    """
    return stable_fingerprint(
        (target.repository, target.head_revision or "", target.base_revision or ""),
        length=ANALYSIS_ID_LENGTH,
    )


@dataclass(frozen=True, slots=True)
class AnalysisSummary:
    """The counters a history row shows, derived from a stored outcome.

    Every field is read off the report. Nothing here is computed from anything
    the report does not already say, which is why a summary can never disagree
    with the analysis it summarises.
    """

    analysis_id: str
    target: AnalysisTarget
    started_at: datetime
    finished_at: datetime
    duration_seconds: float
    schema_version: int
    stats: AnalysisStats
    verdict_counts: Mapping[Verdict, int]
    severity_counts: Mapping[Severity, int]
    finding_count: int
    diagnostic_count: int

    @property
    def broken_count(self) -> int:
        """Findings the symbol table proved false."""
        return self.verdict_counts[Verdict.VERIFIED_BROKEN]


@dataclass(frozen=True, slots=True)
class StoredAnalysis:
    """One persisted run: what it is called, and everything it produced."""

    analysis_id: str
    outcome: AnalysisOutcome

    def __post_init__(self) -> None:
        if not self.analysis_id.strip():
            raise DomainValidationError("A stored analysis must have an identifier")

    @property
    def findings(self) -> tuple[Finding, ...]:
        """Every finding the run produced, in presentation order."""
        return self.outcome.report.findings

    @property
    def diagnostics(self) -> tuple[Diagnostic, ...]:
        """Everything the run could not inspect."""
        return self.outcome.diagnostics

    @property
    def summary(self) -> AnalysisSummary:
        """Return the counters a history row shows."""
        report = self.outcome.report
        return AnalysisSummary(
            analysis_id=self.analysis_id,
            target=report.target,
            started_at=report.started_at,
            finished_at=report.finished_at,
            duration_seconds=report.duration_seconds,
            schema_version=report.schema_version,
            stats=report.stats,
            verdict_counts=report.verdict_counts,
            severity_counts=report.severity_counts,
            finding_count=len(report.findings),
            diagnostic_count=len(self.outcome.diagnostics),
        )

    def finding(self, fingerprint: str) -> Finding | None:
        """Return the finding with ``fingerprint``, or ``None``."""
        for candidate in self.findings:
            if candidate.fingerprint == fingerprint:
                return candidate
        return None


@dataclass(frozen=True, slots=True)
class RepositorySummary:
    """One repository the store has seen, and the last thing it knows about it."""

    repository: str
    analysis_count: int
    latest: StoredAnalysis

    def __post_init__(self) -> None:
        if self.analysis_count < 1:
            raise DomainValidationError(
                "A repository is known because it has an analysis",
                repository=self.repository,
                analysis_count=self.analysis_count,
            )


@dataclass(frozen=True, slots=True)
class Page[T]:
    """One window onto an ordered result set.

    ``total`` counts the whole set, not the window: a reader that cannot see how
    much it is not being shown cannot tell an empty page from an empty store.
    """

    items: tuple[T, ...]
    total: int
    limit: int
    offset: int

    def __post_init__(self) -> None:
        negative = {
            name: value
            for name, value in (
                ("total", self.total),
                ("limit", self.limit),
                ("offset", self.offset),
            )
            if value < 0
        }
        if negative:
            raise DomainValidationError("Page bounds must not be negative", **negative)
        if len(self.items) > self.limit:
            raise DomainValidationError(
                "A page cannot hold more items than its limit",
                limit=self.limit,
                items=len(self.items),
            )

    @classmethod
    def of(cls, items: Sequence[T], *, total: int, limit: int, offset: int) -> Page[T]:
        """Return a page over ``items``."""
        return cls(items=tuple(items), total=total, limit=limit, offset=offset)

    @property
    def has_more(self) -> bool:
        """Whether items exist beyond this window."""
        return self.offset + len(self.items) < self.total

    def __iter__(self) -> Iterator[T]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)


class OutcomeStore(ABC):
    """Persists analysis outcomes so a reader can look at more than the last one.

    Four capabilities and no query language. Filtering, searching, sorting and
    aggregation are presentation concerns and belong to the surface that has a
    reader, not to the thing that keeps bytes - the same division that keeps
    :class:`~veritas.core.ports.source.SourceProvider` at three methods.
    """

    @abstractmethod
    def save(self, outcome: AnalysisOutcome, *, key: str | None = None) -> str:
        """Persist ``outcome`` and return the identifier it is addressed by.

        Args:
            outcome: The report and everything the run could not inspect.
            key: Optional deduplication key. When one is given and an analysis
                is already stored under it, **nothing is written** and the
                existing identifier is returned - which is what makes a repeated
                request for a reproducible target one analysis rather than two.
                A caller must not supply a key for a target that can change
                underneath it, such as a working tree.

        Raises:
            StorageError: If the outcome could not be written.
        """

    @abstractmethod
    def get(self, analysis_id: str) -> StoredAnalysis | None:
        """Return the stored analysis, or ``None`` if there is no such run.

        Raises:
            StorageError: If the store could not be read.
        """

    @abstractmethod
    def find_by_key(self, key: str) -> StoredAnalysis | None:
        """Return the analysis stored under a deduplication ``key``, if any.

        Raises:
            StorageError: If the store could not be read.
        """

    @abstractmethod
    def list_analyses(
        self,
        *,
        repository: str | None = None,
        head_revision: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Page[StoredAnalysis]:
        """Return stored analyses, newest first.

        Ordering is by start time and then by identifier, so a page boundary is
        stable when two runs share an instant.

        Raises:
            StorageError: If the store could not be read.
        """

    @abstractmethod
    def list_repositories(self) -> tuple[RepositorySummary, ...]:
        """Return every repository the store has seen, by name.

        Raises:
            StorageError: If the store could not be read.
        """
