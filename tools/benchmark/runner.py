"""The workloads, and what each one is evidence about.

Three groups, answering three different questions. Running only the first would
describe this repository; running only the second would describe a generator.

``self``       how long a real repository's own documentation takes to verify
``synthetic``  how the cost grows with the number of modules
``revision``   what comparing two revisions costs over scanning one

The third produces **two** measurements, and that is the point. A comparison
timed on its own conflates two changes - a second index, and reading blobs
through git rather than the filesystem - so ``git-scan`` runs the same commit
through the same provider without a base. The difference between the pair is
the double index the register calls debt 29, and nothing else.

Nothing here writes to the repository it measures, and nothing here is allowed
to change what Veritas computes: every workload calls
:meth:`~veritas.analysis.pipeline.AnalysisPipeline.run` exactly the way a
surface does.
"""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from tools.benchmark import corpora
from tools.benchmark.harness import (
    DEFAULT_REPETITIONS,
    DEFAULT_WARMUPS,
    Measurement,
    measure,
    measure_peak_memory,
    with_peak_memory,
)
from veritas.adapters.composition import build_pipeline
from veritas.adapters.git.provider import GitSourceProvider
from veritas.adapters.source.local import WORKTREE, LocalSourceProvider
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.shared.config import Settings

#: The module counts the scaling workload runs at. Chosen to span two orders of
#: magnitude: 1000 modules is larger than most repositories and small enough
#: that the benchmark finishes.
DEFAULT_SIZES: tuple[int, ...] = (50, 200, 1000)


@dataclass(frozen=True, slots=True)
class Options:
    """What a benchmark invocation was asked to do."""

    repetitions: int = DEFAULT_REPETITIONS
    warmups: int = DEFAULT_WARMUPS
    sizes: tuple[int, ...] = DEFAULT_SIZES
    memory: bool = True


def outcome_counters(outcome: AnalysisOutcome) -> Mapping[str, int]:
    """Return the coverage counters that make a timing readable."""
    report = outcome.report
    stats = report.stats
    return {
        "files_scanned": stats.files_scanned,
        "files_skipped": stats.files_skipped,
        "parse_failures": stats.parse_failures,
        "symbols_indexed": stats.symbols_indexed,
        "documents_scanned": stats.documents_scanned,
        "claims_extracted": stats.claims_extracted,
        "findings": len(report.findings),
        "broken": len(report.broken),
        "diagnostics": len(outcome.diagnostics),
    }


def scan(root: Path, settings: Settings) -> Mapping[str, int]:
    """Analyse a working tree the way ``veritas analyze`` does."""
    pipeline = build_pipeline(settings)
    provider = LocalSourceProvider(root, identifier="benchmark")
    return outcome_counters(pipeline.run(provider, WORKTREE))


def scan_git(root: Path, settings: Settings, *, revision: str) -> Mapping[str, int]:
    """Analyse one revision through git, reading blobs rather than the filesystem.

    The control for :func:`compare`. Without it, the comparison's cost mixes two
    changes - a second index, and a different way of reading bytes - and the
    difference could be attributed to whichever one the reader already believed
    in.
    """
    pipeline = build_pipeline(settings)
    provider = GitSourceProvider(root, identifier="benchmark")
    return outcome_counters(pipeline.run(provider, revision))


def compare(root: Path, settings: Settings, *, head: str, base: str) -> Mapping[str, int]:
    """Analyse two revisions the way a pull request does."""
    pipeline = build_pipeline(settings)
    provider = GitSourceProvider(root, identifier="benchmark")
    return outcome_counters(pipeline.run(provider, head, base_revision=base))


def self_scan(root: Path, settings: Settings, options: Options) -> Measurement:
    """Measure a full scan of the repository Veritas lives in."""
    measurement = measure(
        "self-scan",
        "Full scan of the Veritas repository - real documentation, real symbol table.",
        lambda: scan(root, settings),
        repetitions=options.repetitions,
        warmups=options.warmups,
    )
    if not options.memory:
        return measurement
    return with_peak_memory(measurement, measure_peak_memory(lambda: scan(root, settings)))


def synthetic_scan(settings: Settings, options: Options, size: int) -> Measurement:
    """Measure a full scan of a generated repository of ``size`` modules.

    One size per call, so a caller can report progress before each one rather
    than after all of them - a benchmark that takes minutes and says nothing
    until it finishes looks indistinguishable from a hung one.
    """
    directory = Path(tempfile.mkdtemp(prefix=f"veritas-bench-{size}-"))
    work = partial(scan, directory, settings)
    try:
        corpora.generate(directory, modules=size)
        measurement = measure(
            f"synthetic-{size}",
            f"Full scan of a generated repository of {size} modules and {size} documents.",
            work,
            repetitions=options.repetitions,
            warmups=options.warmups,
        )
        if options.memory:
            measurement = with_peak_memory(measurement, measure_peak_memory(work))
    finally:
        shutil.rmtree(directory, ignore_errors=True)
    return measurement


def revision_workloads(
    root: Path, settings: Settings, options: Options, *, head: str, base: str
) -> tuple[Measurement, ...]:
    """Measure a git-backed scan and the comparison that indexes twice.

    Both, always, and in that order: the pair is the measurement. A comparison
    timed on its own says how long a comparison takes; the pair says how much of
    that is the second index and how much is reading blobs through git.
    """
    single = partial(scan_git, root, settings, revision=head)
    double = partial(compare, root, settings, head=head, base=base)

    scan_measurement = measure(
        "git-scan",
        f"Full scan of {head[:12]} read through git rather than the filesystem "
        "- the control for the comparison below.",
        single,
        repetitions=options.repetitions,
        warmups=options.warmups,
    )
    comparison = measure(
        "revision-comparison",
        f"Comparison of {base[:12]} with {head[:12]} - both revisions indexed (debt 29).",
        double,
        repetitions=options.repetitions,
        warmups=options.warmups,
    )
    if not options.memory:
        return (scan_measurement, comparison)
    return (
        with_peak_memory(scan_measurement, measure_peak_memory(single)),
        with_peak_memory(comparison, measure_peak_memory(double)),
    )
