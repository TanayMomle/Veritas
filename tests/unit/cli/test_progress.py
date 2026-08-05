"""When progress is shown, and what happens when the stream will not take it."""

from __future__ import annotations

import io

from veritas.analysis.pipeline import Stage
from veritas.cli.progress import ProgressReporter, progress_for


class Terminal(io.StringIO):
    """A stream that claims to be interactive."""

    def isatty(self) -> bool:
        return True


class Hostile(io.StringIO):
    """A stream that fails every write, the way a closed pipe does."""

    def isatty(self) -> bool:
        return True

    def write(self, _text: str) -> int:
        raise ValueError("I/O operation on closed file")


class TestSelection:
    def test_a_pipe_gets_no_observer_at_all(self):
        assert progress_for(io.StringIO(), quiet=False) is None

    def test_quiet_silences_a_terminal(self):
        assert progress_for(Terminal(), quiet=True) is None

    def test_a_terminal_gets_progress(self):
        assert isinstance(progress_for(Terminal(), quiet=False), ProgressReporter)

    def test_a_stream_that_cannot_say_is_treated_as_a_pipe(self):
        class Mute(io.StringIO):
            def isatty(self) -> bool:
                raise ValueError("detached")

        assert progress_for(Mute(), quiet=False) is None


class TestRendering:
    def test_each_stage_replaces_the_line(self):
        stream = Terminal()
        reporter = ProgressReporter(stream=stream)
        reporter.stage_started(Stage.INDEXING)
        reporter.stage_started(Stage.VERIFYING)
        written = stream.getvalue()
        assert written.startswith("\r  indexing code")
        assert "\r  verifying claims" in written

    def test_finishing_erases_what_was_written(self):
        stream = Terminal()
        reporter = ProgressReporter(stream=stream)
        reporter.stage_started(Stage.EXTRACTING)
        reporter.finished()
        assert stream.getvalue().endswith("\r")

    def test_a_failing_stream_never_fails_the_run(self):
        reporter = ProgressReporter(stream=Hostile())
        reporter.stage_started(Stage.INDEXING)
        reporter.finished()
