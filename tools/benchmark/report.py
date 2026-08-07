"""Two renderings of one run: JSON for a machine, Markdown for a reader.

The Markdown is the one that has an opinion. It leads with the environment,
because a timing without a machine attached is not a measurement, and it prints
the counters beside every timing for the same reason the CLI prints coverage
before findings: a number whose denominator is missing can be quoted to mean
anything.

Neither rendering interprets. "This is fast" is a claim ``docs/performance.md``
makes with the numbers in front of it, not one the tool that took them makes.
"""

from __future__ import annotations

import json

from tools.benchmark.harness import BenchmarkRun, Measurement

_COLUMNS = (
    "Workload",
    "Fastest",
    "Median",
    "Slowest",
    "Peak heap",
    "Files",
    "Symbols",
    "Claims",
    "Findings",
)


def to_json(run: BenchmarkRun) -> str:
    """Return the run as a JSON document, newline-terminated."""
    return json.dumps(run.as_dict(), indent=2, sort_keys=False) + "\n"


def to_markdown(run: BenchmarkRun) -> str:
    """Return the run as a Markdown report, newline-terminated."""
    environment = run.environment
    lines = [
        "# Benchmark results",
        "",
        "Taken by `python -m tools.benchmark`. Methodology, and what these numbers",
        "are and are not evidence for, is in [performance](../performance.md).",
        "",
        "## Environment",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Veritas | {environment.veritas_version} |",
        f"| Commit | `{environment.git_commit or 'unknown'}` |",
        f"| Python | {environment.python_implementation} {environment.python_version} |",
        f"| tree-sitter | {environment.tree_sitter_version} |",
        f"| Operating system | {environment.operating_system} |",
        f"| Machine | {environment.machine} |",
        f"| Processor | {environment.processor} |",
        f"| Logical CPUs | {environment.cpu_count if environment.cpu_count else 'unknown'} |",
        f"| Taken at | {environment.taken_at} |",
        "",
        "## Results",
        "",
        f"Each workload was run {run.warmups} time(s) to warm the page cache, then",
        "timed over the repetitions below. Peak heap is a separate `tracemalloc`",
        "pass and is not included in the timings.",
        "",
        "| " + " | ".join(_COLUMNS) + " |",
        "| " + " | ".join("---" for _ in _COLUMNS) + " |",
    ]
    lines.extend(_row(measurement) for measurement in run.measurements)
    lines.append("")
    lines.append("## What each workload is")
    lines.append("")
    for measurement in run.measurements:
        lines.append(
            f"- **{measurement.name}** ({measurement.repetitions} repetitions) - "
            f"{measurement.description}"
        )
    if run.notes:
        lines.extend(["", "## Notes", ""])
        lines.extend(f"- {note}" for note in run.notes)
    lines.append("")
    return "\n".join(lines)


def _row(measurement: Measurement) -> str:
    """Return one Markdown table row for ``measurement``."""
    counters = measurement.counters
    cells = (
        f"`{measurement.name}`",
        _seconds(measurement.fastest),
        _seconds(measurement.median),
        _seconds(measurement.slowest),
        _bytes(measurement.peak_bytes),
        str(counters.get("files_scanned", 0)),
        str(counters.get("symbols_indexed", 0)),
        str(counters.get("claims_extracted", 0)),
        str(counters.get("findings", 0)),
    )
    return "| " + " | ".join(cells) + " |"


def _seconds(value: float) -> str:
    """Return a duration in seconds.

    Three decimals: more would be resolution five repetitions cannot support.
    """
    return f"{value:.3f} s"


def _bytes(value: int | None) -> str:
    """Return a byte count in MiB, or ``n/a`` when memory was not measured."""
    if value is None:
        return "n/a"
    return f"{value / (1024 * 1024):.1f} MiB"
