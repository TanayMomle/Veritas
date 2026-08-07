"""Timing, repetition, statistics, and the environment a result was taken in.

Three decisions are worth stating, because a benchmark whose method is not
written down is an anecdote:

**The minimum is reported, and it is not "typical".** For CPU-bound work on a
shared machine, noise is one-sided: nothing makes a run finish faster than the
work takes, and everything else makes it slower. The minimum is therefore the
least contaminated estimate of the work itself. The median and p95 are reported
beside it because the minimum says nothing about what a *user* waits for, and a
result with only one of the three is easy to quote dishonestly.

**Memory is measured in a separate pass.** ``tracemalloc`` instruments every
allocation, so a run under it is not the run that was timed. Fusing the two
would produce two numbers, both wrong.

**Counters travel with timings.** "1.4 seconds" is unreadable without "over
118 files, 512 symbols and 204 claims" beside it - the same argument the CLI's
report makes for printing its coverage counters before its findings.
"""

from __future__ import annotations

import os
import platform
import statistics
import time
import tracemalloc
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as distribution_version
from typing import Final

from veritas import __version__

#: Runs discarded before measurement begins. One is enough here: the work is
#: dominated by parsing files that the operating system has just been asked to
#: read, and the effect being excluded is the cold page cache, not a JIT.
DEFAULT_WARMUPS: Final = 1

#: Repetitions kept. Five is a compromise: the 1000-module workload takes long
#: enough that twenty would make the suite something nobody runs, and fewer than
#: five makes a median meaningless.
DEFAULT_REPETITIONS: Final = 5


@dataclass(frozen=True, slots=True)
class Environment:
    """What the numbers were taken on. Recorded with every result, always."""

    python_version: str
    python_implementation: str
    operating_system: str
    os_release: str
    machine: str
    processor: str
    cpu_count: int | None
    veritas_version: str
    tree_sitter_version: str
    git_commit: str
    taken_at: str

    def as_dict(self) -> dict[str, object]:
        """Return the environment as JSON-ready data."""
        return {
            "python_version": self.python_version,
            "python_implementation": self.python_implementation,
            "operating_system": self.operating_system,
            "os_release": self.os_release,
            "machine": self.machine,
            "processor": self.processor,
            "cpu_count": self.cpu_count,
            "veritas_version": self.veritas_version,
            "tree_sitter_version": self.tree_sitter_version,
            "git_commit": self.git_commit,
            "taken_at": self.taken_at,
        }


@dataclass(frozen=True, slots=True)
class Measurement:
    """One workload, timed several times."""

    name: str
    description: str
    repetitions: int
    seconds: tuple[float, ...]
    counters: Mapping[str, int] = field(default_factory=dict)
    peak_bytes: int | None = None

    @property
    def fastest(self) -> float:
        """The least noise-contaminated estimate of the work itself."""
        return min(self.seconds)

    @property
    def median(self) -> float:
        """The middle run: what a caller would usually wait for."""
        return statistics.median(self.seconds)

    @property
    def slowest(self) -> float:
        """The worst run kept.

        Reported instead of a p95, which over five samples would be arithmetic
        dressed up as a percentile.
        """
        return max(self.seconds)

    def as_dict(self) -> dict[str, object]:
        """Return the measurement as JSON-ready data."""
        return {
            "name": self.name,
            "description": self.description,
            "repetitions": self.repetitions,
            "seconds": list(self.seconds),
            "fastest_seconds": self.fastest,
            "median_seconds": self.median,
            "slowest_seconds": self.slowest,
            "counters": dict(self.counters),
            "peak_bytes": self.peak_bytes,
        }


@dataclass(frozen=True, slots=True)
class BenchmarkRun:
    """Every measurement taken in one invocation, and where they were taken."""

    environment: Environment
    measurements: tuple[Measurement, ...]
    warmups: int
    notes: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, object]:
        """Return the run as JSON-ready data."""
        return {
            "environment": self.environment.as_dict(),
            "warmups": self.warmups,
            "measurements": [measurement.as_dict() for measurement in self.measurements],
            "notes": list(self.notes),
        }


def capture_environment(*, git_commit: str = "") -> Environment:
    """Return the machine, interpreter and revision a result belongs to."""
    return Environment(
        python_version=platform.python_version(),
        python_implementation=platform.python_implementation(),
        operating_system=f"{platform.system()} {platform.version()}".strip(),
        os_release=platform.release(),
        machine=platform.machine(),
        processor=platform.processor() or "unknown",
        cpu_count=_cpu_count(),
        veritas_version=_veritas_version(),
        tree_sitter_version=_tree_sitter_version(),
        git_commit=git_commit,
        taken_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )


def measure(
    name: str,
    description: str,
    work: Callable[[], Mapping[str, int]],
    *,
    repetitions: int = DEFAULT_REPETITIONS,
    warmups: int = DEFAULT_WARMUPS,
) -> Measurement:
    """Time ``work`` and return the result with the counters it reported.

    ``work`` is called ``warmups + repetitions`` times and must be idempotent -
    every workload here reads a repository and writes nothing, which is what
    makes repetition legitimate rather than an average over different jobs.

    Args:
        name: A stable identifier; results are compared across runs by it.
        description: What the number is evidence about, in one sentence.
        work: The workload. Returns the counters that make its timing readable.
        repetitions: Runs kept.
        warmups: Runs discarded first.

    Raises:
        ValueError: If fewer than one repetition is asked for.
    """
    if repetitions < 1:
        raise ValueError("a measurement needs at least one repetition")

    for _ in range(warmups):
        work()

    seconds: list[float] = []
    counters: Mapping[str, int] = {}
    for _ in range(repetitions):
        started = time.perf_counter()
        counters = work()
        seconds.append(time.perf_counter() - started)

    return Measurement(
        name=name,
        description=description,
        repetitions=repetitions,
        seconds=tuple(seconds),
        counters=counters,
    )


def measure_peak_memory(work: Callable[[], Mapping[str, int]]) -> int:
    """Return the peak Python heap ``work`` reaches, in bytes.

    Taken in its own pass, and never folded into a timing: ``tracemalloc`` hooks
    every allocation and inflates the very thing the timing is measuring.
    """
    tracemalloc.start()
    try:
        work()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return peak


def with_peak_memory(measurement: Measurement, peak_bytes: int) -> Measurement:
    """Return ``measurement`` carrying the peak memory of a separate pass."""
    return Measurement(
        name=measurement.name,
        description=measurement.description,
        repetitions=measurement.repetitions,
        seconds=measurement.seconds,
        counters=measurement.counters,
        peak_bytes=peak_bytes,
    )


def _cpu_count() -> int | None:
    """Return the number of usable CPUs, or ``None`` when it cannot be known."""
    return os.cpu_count()


def _veritas_version() -> str:
    """Return the version of the package being measured."""
    return __version__


def _tree_sitter_version() -> str:
    """Return the installed tree-sitter version, or why it is not known."""
    try:
        return distribution_version("tree-sitter")
    except PackageNotFoundError:  # pragma: no cover - the parsing extra is required
        return "not installed"
