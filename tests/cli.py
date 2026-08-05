"""Helpers for the command-line tests.

Every CLI test drives the real entry point in-process: the real parser, the real
adapters, the real engine, against a real directory. The only thing faked is
time, because a report carries timestamps and a snapshot cannot compare against
a clock.

Streams are passed in rather than captured from the process, so a test reads
exactly what a user would have seen on each of them - and so ``--format json``
writing a document to standard output while progress and errors go elsewhere is
a property a test can assert rather than a claim in a docstring.
"""

from __future__ import annotations

import io
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from veritas.analysis.pipeline import AnalysisOutcome
from veritas.cli.exits import ExitCode
from veritas.cli.main import run
from veritas.cli.wiring import WORKTREE, build_pipeline, build_provider
from veritas.shared.config import Settings

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "cli"

#: A repository whose documentation is wrong on purpose.
DEMO_REPOSITORY = FIXTURE_ROOT / "repo"

REPORT_TEXT_SNAPSHOT = "report.txt"
REPORT_JSON_SNAPSHOT = "report.json"

#: The instant every test run happens at. Fixed so a report's timestamps, and
#: therefore its rendering, are the same on every machine.
FROZEN_TIME = datetime(2026, 8, 5, 9, 0, 0, tzinfo=UTC)


def frozen_clock() -> datetime:
    """Return the one instant the test suite runs at."""
    return FROZEN_TIME


@dataclass(frozen=True, slots=True)
class Invocation:
    """What one command-line run produced."""

    exit_code: ExitCode
    stdout: str
    stderr: str

    @property
    def lines(self) -> list[str]:
        """Standard output, split for readable assertions."""
        return self.stdout.splitlines()


def invoke(*argv: str) -> Invocation:
    """Run ``veritas`` with ``argv`` and return everything it produced."""
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run(argv, stdout=stdout, stderr=stderr, clock=frozen_clock)
    return Invocation(exit_code=code, stdout=stdout.getvalue(), stderr=stderr.getvalue())


def analyse(repository: Path = DEMO_REPOSITORY) -> AnalysisOutcome:
    """Return the outcome the CLI would render, without rendering it."""
    pipeline = build_pipeline(Settings(), clock=frozen_clock)
    return pipeline.run(build_provider(repository), WORKTREE)


def read_snapshot(name: str) -> str:
    """Return a recorded rendering."""
    return (FIXTURE_ROOT / name).read_text(encoding="utf-8")


def write_snapshot(name: str, content: str) -> None:
    """Overwrite a recorded rendering. Used only by the regenerator.

    Newlines are written literally for the reason ``tests.golden`` gives:
    development happens on Windows and CI runs on Linux, and a snapshot whose
    line endings depend on who regenerated it is a diff nobody can read.
    """
    (FIXTURE_ROOT / name).write_text(content, encoding="utf-8", newline="\n")


def repository_files(root: Path) -> Sequence[str]:
    """Return every path under ``root``, POSIX-style. For traversal assertions."""
    return sorted(
        item.relative_to(root).as_posix() for item in root.rglob("*") if item.is_file()
    )
