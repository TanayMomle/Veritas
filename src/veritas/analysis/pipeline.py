"""One revision in, one report out - the stages of ``overview.md`` composed.

Every stage already exists and none of them is changed here. The pipeline owns
the order they run in, what each hands the next, and how their two kinds of
output are folded into one answer. It is the seam
:mod:`veritas.analysis.code.registry` describes when it says a composition root
decides which adapters are in play: the root supplies the parts, this object
sequences them, and neither the CLI nor a later worker re-derives the sequence.

**Diagnostics travel beside the report, not inside it.**
:class:`~veritas.core.models.AnalysisReport` has no channel for a
:class:`~veritas.analysis.diagnostics.Diagnostic`, and it cannot grow one:
``Diagnostic`` belongs to this layer and ``AnalysisReport`` to
:mod:`veritas.core`, which may not import upwards. Moving the type into the core
would rewrite three frozen phases to serve one caller. So the pipeline returns an
:class:`AnalysisOutcome` carrying both, and every consumer that must not lose
coverage gaps takes the outcome rather than the report. See
``docs/adr/0007-cli-report-surface.md``.

**The counters describe the code pass.** Both stages read files and both read
every ``.py`` - once for symbols, once for docstrings - so summing their file
counters would report a repository twice its real size. ``files_scanned``,
``files_skipped``, ``parse_failures`` and ``symbols_indexed`` are therefore the
indexer's, while ``documents_scanned`` and ``claims_extracted`` are extraction's.
Nothing is lost by the choice: a document the collector could not read is a
diagnostic, and diagnostics from both stages are carried in full.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable

from veritas.analysis.code.indexer import IndexResult, SymbolIndexer
from veritas.analysis.diagnostics import Diagnostic
from veritas.analysis.docs.pipeline import ClaimPipeline
from veritas.analysis.docs.provenance import ExtractionResult
from veritas.analysis.verification.engine import VerificationEngine
from veritas.core.models.analysis import (
    AnalysisContext,
    AnalysisReport,
    AnalysisStats,
    AnalysisTarget,
)
from veritas.core.ports.source import SourceProvider

__all__ = [
    "AnalysisOutcome",
    "AnalysisPipeline",
    "Clock",
    "ProgressObserver",
    "Stage",
]

#: How a run learns what time it is. Injected so a caller that must produce
#: byte-identical output twice - a snapshot test - can freeze it.
Clock = Callable[[], datetime]


def _utc_now() -> datetime:
    """Return the current instant, timezone-aware as the report requires."""
    return datetime.now(UTC)


class Stage(StrEnum):
    """The stages of one analysis run, in the order they execute."""

    #: Repository source becomes the symbol table the verdicts rest on.
    INDEXING = "indexing"
    #: Documentation becomes claims.
    EXTRACTING = "extracting"
    #: Claims meet the symbol table.
    VERIFYING = "verifying"


@runtime_checkable
class ProgressObserver(Protocol):
    """Told when a stage begins, so an interface can show progress.

    A :class:`~typing.Protocol` rather than a port: the pipeline makes no
    decision based on what it is told, and an implementation that raised would
    be a bug in the interface layer rather than an analysis failure. Nothing
    here may influence a finding.
    """

    def stage_started(self, stage: Stage) -> None:
        """Called once, immediately before ``stage`` begins."""

    def finished(self) -> None:
        """Called once, after the last stage, whether or not findings exist."""


@dataclass(frozen=True, slots=True)
class _Silent:
    """The observer a run without an interface uses."""

    def stage_started(self, stage: Stage) -> None:
        """Ignore the stage."""

    def finished(self) -> None:
        """Ignore the end of the run."""


@dataclass(frozen=True, slots=True)
class AnalysisOutcome:
    """Everything one run produced: the answer, and the limits of the answer.

    Attributes:
        report: The findings, the counters and what was analysed.
        diagnostics: What could not be analysed, from every stage, ordered by
            location. Never folded into the report - see the module docstring.
    """

    report: AnalysisReport
    diagnostics: tuple[Diagnostic, ...] = ()


@dataclass(frozen=True, slots=True)
class AnalysisPipeline:
    """Runs every stage of an analysis over one revision.

    Attributes:
        indexer: Builds the symbol table.
        claims: Builds the claim set.
        engine: Decides a verdict for every claim.
        clock: Where ``started_at`` and ``finished_at`` come from.
    """

    indexer: SymbolIndexer
    claims: ClaimPipeline
    engine: VerificationEngine
    # ``slots=True`` stores the default on ``__init__`` rather than on the
    # class, so a plain function here is called, never bound as a method.
    clock: Clock = field(default=_utc_now)

    def run(
        self,
        provider: SourceProvider,
        revision: str,
        *,
        prefixes: Sequence[str] = (),
        observer: ProgressObserver | None = None,
    ) -> AnalysisOutcome:
        """Return the report for ``revision``, and everything it could not see.

        A full scan: documentation is read at ``revision`` and checked against
        the symbol table for the same revision, with no diff to explain a
        contradiction with. ``docs/adr/0006-verification-evidence-and-abstention.md``
        provides for this mode explicitly - the head table decides a verdict, a
        change would only have explained it - at the cost of the two rules that
        require change evidence proving nothing.

        Args:
            provider: Read-only access to the repository.
            revision: The revision to analyse.
            prefixes: Optional path prefixes to restrict the analysis to.
            observer: Told when each stage begins. Never consulted.

        Raises:
            SourceUnavailableError: If the revision cannot be listed. A revision
                that cannot be enumerated is not a degraded run, it is no run.
        """
        watcher: ProgressObserver = _Silent() if observer is None else observer
        started_at = self.clock()

        watcher.stage_started(Stage.INDEXING)
        indexed = self.indexer.index(provider, revision, prefixes=prefixes)

        watcher.stage_started(Stage.EXTRACTING)
        extracted = self.claims.run(
            provider, revision, symbols=indexed.table, prefixes=prefixes
        )

        watcher.stage_started(Stage.VERIFYING)
        verified = self.engine.verify(
            AnalysisContext(symbols=indexed.table, claims=extracted.claims)
        )
        watcher.finished()

        report = AnalysisReport.build(
            target=AnalysisTarget(repository=provider.identifier, head_revision=revision),
            started_at=started_at,
            finished_at=self.clock(),
            findings=verified.findings,
            stats=_merge_stats(indexed, extracted),
        )
        return AnalysisOutcome(
            report=report,
            diagnostics=_merge_diagnostics(indexed.diagnostics, extracted.diagnostics),
        )


def _merge_diagnostics(
    *sources: Sequence[Diagnostic],
) -> tuple[Diagnostic, ...]:
    """Return every diagnostic once, ordered by location.

    Both passes read every ``.py`` file, so a module with a syntax error fails
    in both and reports the same gap twice. It is one gap. Deduplication is by
    the whole diagnostic - code, message, location and subject - so two genuinely
    different problems in one file both survive.
    """
    unique = dict.fromkeys(item for source in sources for item in source)
    return tuple(sorted(unique, key=lambda item: item.sort_key))


def _merge_stats(indexed: IndexResult, extracted: ExtractionResult) -> AnalysisStats:
    """Return one set of counters over both passes.

    File counters come from the code pass and document counters from the
    documentation pass, because the two passes read overlapping file sets and
    adding them would double-count every module. The module docstring argues it.
    """
    return AnalysisStats(
        files_scanned=indexed.stats.files_scanned,
        files_skipped=indexed.stats.files_skipped,
        parse_failures=indexed.stats.parse_failures,
        symbols_indexed=indexed.stats.symbols_indexed,
        documents_scanned=extracted.stats.documents_scanned,
        claims_extracted=extracted.stats.claims_extracted,
    )
