"""The section that says what was not checked."""

from __future__ import annotations

from pathlib import Path

from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode
from veritas.cli.options import AnalyzeOptions, Verbosity
from veritas.cli.render import renderer_for
from veritas.cli.render.diagnostics import NORMAL_LIMIT, DiagnosticsRenderer
from veritas.cli.render.text import TextRenderer
from veritas.core.models import SourceLocation


def diagnostics(count: int) -> tuple[Diagnostic, ...]:
    return tuple(
        Diagnostic(
            code=DiagnosticCode.PARSE_FAILED,
            message="File contains a syntax error",
            location=SourceLocation.at(f"src/module_{index:02d}.py", 1),
            subject=f"src/module_{index:02d}.py",
        )
        for index in range(count)
    )


class TestSection:
    def test_nothing_is_printed_when_nothing_was_missed(self):
        assert DiagnosticsRenderer().lines(()) == []

    def test_the_heading_carries_the_true_count(self):
        rendered = DiagnosticsRenderer().lines(diagnostics(3))
        assert rendered[0] == "Diagnostics (3)"
        assert len(rendered) == 4

    def test_each_line_says_where_and_why(self):
        rendered = DiagnosticsRenderer().lines(diagnostics(1))
        assert rendered[1] == "  src/module_00.py:1 parse_failed: File contains a syntax error"


class TestTruncation:
    def test_a_long_list_is_capped_and_the_remainder_counted(self):
        rendered = DiagnosticsRenderer().lines(diagnostics(NORMAL_LIMIT + 3))
        assert rendered[0] == f"Diagnostics ({NORMAL_LIMIT + 3})"
        assert rendered[-1] == "  ... and 3 more; use --verbose to list every one"
        assert len(rendered) == NORMAL_LIMIT + 2

    def test_no_limit_lists_every_one(self):
        rendered = DiagnosticsRenderer(limit=None).lines(diagnostics(NORMAL_LIMIT + 3))
        assert len(rendered) == NORMAL_LIMIT + 4
        assert "more" not in rendered[-1]


class TestSelection:
    def test_verbose_lifts_the_cap(self):
        options = AnalyzeOptions(path=Path(), verbosity=Verbosity.VERBOSE)
        renderer = renderer_for(options)
        assert isinstance(renderer, TextRenderer)
        assert renderer.diagnostics.limit is None

    def test_the_default_view_keeps_it(self):
        renderer = renderer_for(AnalyzeOptions(path=Path()))
        assert isinstance(renderer, TextRenderer)
        assert renderer.diagnostics.limit == NORMAL_LIMIT
