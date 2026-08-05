"""Renderers: a finished analysis becomes text.

A renderer reads an :class:`~veritas.analysis.pipeline.AnalysisOutcome` and
returns a string. It takes no stream, writes no file and holds no state, which is
what makes every one of them testable by comparing two strings - and what makes
it impossible for one to alter a finding on the way past.

Choosing a renderer is a lookup, not a branch: a third format is a class and one
entry in :data:`RENDERERS`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Protocol, runtime_checkable

from veritas.analysis.pipeline import AnalysisOutcome
from veritas.cli.options import AnalyzeOptions, OutputFormat
from veritas.cli.render.diagnostics import NORMAL_LIMIT, DiagnosticsRenderer
from veritas.cli.render.json_report import JsonRenderer
from veritas.cli.render.text import TextRenderer

__all__ = [
    "RENDERERS",
    "DiagnosticsRenderer",
    "JsonRenderer",
    "Renderer",
    "TextRenderer",
    "renderer_for",
]


@runtime_checkable
class Renderer(Protocol):
    """Turns an outcome into the text one output stream receives."""

    def render(self, outcome: AnalysisOutcome) -> str:
        """Return the rendered report, newline-terminated."""


def _text_renderer(options: AnalyzeOptions) -> Renderer:
    """Return the human renderer, told how much to show.

    ``--verbose`` lifts the cap on diagnostics as well as on findings: a reader
    who asked for everything is asking for the whole coverage record.
    """
    # ``slots=True`` turns a class-level default into a descriptor, so the cap is
    # read from the constant rather than off ``DiagnosticsRenderer.limit``.
    limit = None if options.is_verbose else NORMAL_LIMIT
    return TextRenderer(
        verbosity=options.verbosity,
        diagnostics=DiagnosticsRenderer(limit=limit),
    )


def _json_renderer(options: AnalyzeOptions) -> Renderer:
    """Return the machine renderer. Verbosity never filters it."""
    del options  # A machine consumer filters for itself; it gets everything.
    return JsonRenderer()


#: Which renderer answers which ``--format``.
RENDERERS: Mapping[OutputFormat, Callable[[AnalyzeOptions], Renderer]] = MappingProxyType(
    {
        OutputFormat.TEXT: _text_renderer,
        OutputFormat.JSON: _json_renderer,
    }
)


def renderer_for(options: AnalyzeOptions) -> Renderer:
    """Return the renderer ``options`` selected."""
    return RENDERERS[options.output_format](options)
