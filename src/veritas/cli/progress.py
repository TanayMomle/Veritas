"""Telling a waiting human that something is happening.

Three constraints decide the whole design.

**It goes to standard error.** ``--format json`` writes a document to standard
output; a progress line in the middle of it would corrupt the thing a consumer
is parsing. Errors and progress share a stream precisely because neither is the
output.

**It is off unless a terminal is watching.** A carriage return is progress at a
prompt and line noise in a build log, so a non-interactive stream gets nothing at
all - which also keeps the transcript of a CI run byte-stable.

**It cannot fail the run.** The observer is told what stage started and answers
nothing; a display that raised would turn a rendering problem into a lost
analysis, so writes are attempted and their failures dropped.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import IO, Final

from veritas.analysis.pipeline import ProgressObserver, Stage

__all__ = ["ProgressReporter", "progress_for"]

#: What each stage is called while a human waits for it.
STAGE_LABELS: Final[dict[Stage, str]] = {
    Stage.INDEXING: "indexing code",
    Stage.EXTRACTING: "reading documentation",
    Stage.VERIFYING: "verifying claims",
}

#: Wide enough to erase the longest label plus its prefix.
_WIDTH: Final = 40


@dataclass(frozen=True, slots=True)
class ProgressReporter:
    """Writes a single self-erasing line to a terminal."""

    stream: IO[str]

    def stage_started(self, stage: Stage) -> None:
        """Replace the line with the stage that just began."""
        self._write(f"\r  {STAGE_LABELS[stage]:<{_WIDTH}}")

    def finished(self) -> None:
        """Erase the line, leaving the report to start at column zero."""
        self._write(f"\r{'':<{_WIDTH + 2}}\r")

    def _write(self, text: str) -> None:
        """Write and flush, ignoring a stream that has gone away."""
        try:
            self.stream.write(text)
            self.stream.flush()
        except (OSError, ValueError):
            # A closed or redirected stream is not a reason to lose a report.
            return


def progress_for(stream: IO[str], *, quiet: bool) -> ProgressObserver | None:
    """Return the observer for this invocation, or ``None`` to show nothing.

    ``None`` rather than a second do-nothing observer: the pipeline already
    treats a missing observer as silence, and two implementations of nothing is
    one more than the codebase needs.
    """
    if quiet or not _is_terminal(stream):
        return None
    return ProgressReporter(stream=stream)


def _is_terminal(stream: IO[str]) -> bool:
    """Return whether ``stream`` is a terminal, tolerating a stream that cannot say."""
    try:
        return stream.isatty()
    except (OSError, ValueError):
        return False
