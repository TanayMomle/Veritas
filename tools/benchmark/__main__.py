"""``python -m tools.benchmark`` - run the workloads and write the results.

Deliberately not a pytest module. A benchmark that runs in the test suite either
asserts a timing, which makes the suite flaky on a shared runner, or asserts
nothing, which makes it a slow no-op. What *is* in the suite is this harness's
own behaviour: that the corpus generator is deterministic, that the statistics
are right, that the report renders, and that this argument surface rejects what
it should (``tests/unit/tools/``).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from tools.benchmark import report, runner
from tools.benchmark.harness import (
    DEFAULT_REPETITIONS,
    DEFAULT_WARMUPS,
    BenchmarkRun,
    Measurement,
    capture_environment,
)
from tools.benchmark.runner import DEFAULT_SIZES, Options
from veritas.shared.config import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent.parent

WORKLOADS = ("self", "synthetic", "revision")


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    """Return the parsed command line."""
    parser = argparse.ArgumentParser(
        prog="tools.benchmark", description="Measure Veritas on this machine."
    )
    parser.add_argument(
        "--workload",
        action="append",
        choices=[*WORKLOADS, "all"],
        help="which workloads to run (repeatable; default: all)",
    )
    parser.add_argument(
        "--repetitions",
        type=_at_least_one,
        default=DEFAULT_REPETITIONS,
        help="timed runs kept per workload",
    )
    parser.add_argument(
        "--warmups",
        type=_non_negative,
        default=DEFAULT_WARMUPS,
        help="runs discarded before timing",
    )
    parser.add_argument(
        "--sizes",
        type=_sizes,
        default=DEFAULT_SIZES,
        help="comma-separated module counts for the synthetic workload",
    )
    parser.add_argument(
        "--no-memory", action="store_true", help="skip the separate tracemalloc pass"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="directory to write benchmark.json and benchmark.md into",
    )
    return parser.parse_args(argv)


def _at_least_one(raw: str) -> int:
    """Return ``raw`` as a positive integer.

    Raises:
        ArgumentTypeError: If it is not one.
    """
    return _bounded(raw, minimum=1)


def _non_negative(raw: str) -> int:
    """Return ``raw`` as a non-negative integer.

    Raises:
        ArgumentTypeError: If it is not one.
    """
    return _bounded(raw, minimum=0)


def _bounded(raw: str, *, minimum: int) -> int:
    """Return ``raw`` as an integer no smaller than ``minimum``.

    Raises:
        ArgumentTypeError: If it is not an integer, or is below ``minimum``.
    """
    try:
        value = int(raw)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected an integer, got {raw!r}") from None
    if value < minimum:
        raise argparse.ArgumentTypeError(f"expected at least {minimum}, got {value}")
    return value


def _sizes(raw: str) -> tuple[int, ...]:
    """Return the comma-separated module counts ``raw`` names.

    Validated here rather than at use, so a typo fails in argparse's own words
    instead of as a traceback several minutes into a benchmark.

    Raises:
        ArgumentTypeError: If any entry is not a positive integer.
    """
    return tuple(_at_least_one(entry.strip()) for entry in raw.split(",") if entry.strip())


def selected(argument: list[str] | None) -> tuple[str, ...]:
    """Return the workloads to run."""
    if not argument or "all" in argument:
        return WORKLOADS
    return tuple(dict.fromkeys(argument))


def main(argv: list[str] | None = None) -> int:
    """Run the benchmark. Returns the process exit code."""
    arguments = parse_arguments(argv)
    options = Options(
        repetitions=arguments.repetitions,
        warmups=arguments.warmups,
        sizes=arguments.sizes,
        memory=not arguments.no_memory,
    )
    settings = Settings()
    workloads = selected(arguments.workload)
    measurements: list[Measurement] = []
    notes: list[str] = []

    if "self" in workloads:
        sys.stderr.write("running self-scan\n")
        measurements.append(runner.self_scan(REPOSITORY_ROOT, settings, options))

    if "synthetic" in workloads:
        for size in options.sizes:
            sys.stderr.write(f"running synthetic-{size}\n")
            measurements.append(runner.synthetic_scan(settings, options, size))

    if "revision" in workloads:
        head, base = _revisions()
        if base is None:
            notes.append(
                "The revision-comparison workload was skipped: this checkout has no "
                "parent commit to compare against."
            )
        else:
            sys.stderr.write("running git-scan and revision-comparison\n")
            measurements.extend(
                runner.revision_workloads(REPOSITORY_ROOT, settings, options, head=head, base=base)
            )

    run = BenchmarkRun(
        environment=capture_environment(git_commit=_commit()),
        measurements=tuple(measurements),
        warmups=options.warmups,
        notes=tuple(notes),
    )

    document = report.to_json(run)
    markdown = report.to_markdown(run)
    if arguments.output is None:
        sys.stdout.write(markdown)
    else:
        arguments.output.mkdir(parents=True, exist_ok=True)
        (arguments.output / "benchmark.json").write_text(document, encoding="utf-8", newline="\n")
        (arguments.output / "benchmark.md").write_text(markdown, encoding="utf-8", newline="\n")
        sys.stderr.write(f"wrote benchmark.json and benchmark.md to {arguments.output}\n")
    return 0


def _revisions() -> tuple[str, str | None]:
    """Return the head revision and its parent, or ``None`` when there is none."""
    head = _git("rev-parse", "HEAD").strip()
    try:
        return head, _git("rev-parse", "HEAD~1").strip()
    except subprocess.CalledProcessError:
        return head, None


def _commit() -> str:
    """Return the short commit the measurements belong to."""
    try:
        return _git("rev-parse", "--short", "HEAD").strip()
    except subprocess.CalledProcessError:  # pragma: no cover - a repository is assumed
        return ""


def _git(*arguments: str) -> str:
    """Return the standard output of a git command run at the repository root.

    Raises:
        CalledProcessError: If git exits non-zero.
    """
    completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
        ["git", *arguments],  # noqa: S607 - git is resolved from PATH by design
        capture_output=True,
        check=True,
        cwd=REPOSITORY_ROOT,
        text=True,
    )
    return completed.stdout


if __name__ == "__main__":  # pragma: no cover - process entry point
    raise SystemExit(main())
