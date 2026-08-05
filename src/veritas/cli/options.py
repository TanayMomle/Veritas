"""What one invocation asked for, as a typed value.

Parsing produces this and nothing else consults ``argparse``. The command, the
renderers and the progress display all read a frozen object with real types, so
a flag that changes shape breaks at the one place that reads the command line
rather than wherever a string was compared.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum, StrEnum
from pathlib import Path

__all__ = ["AnalyzeOptions", "FailOn", "OutputFormat", "Verbosity"]


class OutputFormat(StrEnum):
    """How a report is rendered."""

    #: For a human, at a terminal or in a build log.
    TEXT = "text"
    #: For a machine. Complete: every finding, every diagnostic, every counter.
    JSON = "json"


class FailOn(StrEnum):
    """What makes the process exit non-zero.

    Two values, and the shortage is the point. ``LIKELY_STALE`` is documented as
    a verdict that *never* blocks, so a threshold that included it would
    contradict the domain model; and a threshold expressed in severities would
    let policy suppress a contradiction the symbol table proved.
    """

    #: Any ``VERIFIED_BROKEN`` finding fails the run. The default.
    BROKEN = "broken"
    #: Nothing fails the run. Report-only mode, for a pipeline that wants the
    #: output without the gate.
    NONE = "none"


class Verbosity(IntEnum):
    """How much of a report a human is shown.

    An ordered scale rather than two booleans, so a renderer asks whether it is
    *at least* verbose instead of reconstructing the intent from a pair of flags.
    """

    #: Findings only, and nothing at all when there are none.
    QUIET = 0
    #: Summary, actionable findings, and the diagnostics that limit them.
    NORMAL = 1
    #: Every finding, including the abstentions that are the coverage record.
    VERBOSE = 2


@dataclass(frozen=True, slots=True)
class AnalyzeOptions:
    """A parsed ``veritas analyze`` invocation.

    Attributes:
        path: The repository root to analyse.
        output_format: How to render the report.
        output: Where to write it. ``None`` writes to standard output.
        fail_on: What makes the process exit non-zero.
        include: Path prefixes to restrict the analysis to. Empty means all.
        verbosity: How much of the report a human is shown.
    """

    path: Path
    output_format: OutputFormat = OutputFormat.TEXT
    output: Path | None = None
    fail_on: FailOn = FailOn.BROKEN
    include: tuple[str, ...] = ()
    verbosity: Verbosity = Verbosity.NORMAL

    @property
    def is_quiet(self) -> bool:
        """Whether output is reduced to findings alone."""
        return self.verbosity is Verbosity.QUIET

    @property
    def is_verbose(self) -> bool:
        """Whether every finding is shown, abstentions included."""
        return self.verbosity is Verbosity.VERBOSE
