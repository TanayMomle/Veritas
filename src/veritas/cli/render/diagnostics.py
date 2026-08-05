"""Rendering what the analysis could not see.

A diagnostic is not a finding and is never presented as one: it makes no claim
about documentation, it says where the engine stopped being able to check any.
Printing them beside the findings is the point of them existing - "no findings"
over a repository half of which failed to parse is a sentence a reader must not
be allowed to believe.

They are shown at every verbosity except ``--quiet``, and truncated at
:data:`NORMAL_LIMIT` unless ``--verbose`` asks for the lot: a generated tree can
produce hundreds, and a wall of them buries the findings the reader came for.
The count is always exact, so the truncation cannot hide the size of the gap.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from veritas.analysis.diagnostics import Diagnostic

__all__ = ["NORMAL_LIMIT", "DiagnosticsRenderer"]

#: How many diagnostics are listed before the rest are counted rather than
#: printed. Chosen to fit a terminal beside a summary, not measured.
NORMAL_LIMIT: Final = 10


@dataclass(frozen=True, slots=True)
class DiagnosticsRenderer:
    """Renders the diagnostics section of a text report."""

    #: Maximum listed before truncating. ``None`` lists every one.
    limit: int | None = NORMAL_LIMIT

    def lines(self, diagnostics: Sequence[Diagnostic]) -> list[str]:
        """Return the section, or nothing at all when there is no gap to report."""
        if not diagnostics:
            return []
        shown = diagnostics if self.limit is None else diagnostics[: self.limit]
        rendered = [f"Diagnostics ({len(diagnostics)})"]
        rendered.extend(f"  {diagnostic}" for diagnostic in shown)
        remaining = len(diagnostics) - len(shown)
        if remaining:
            rendered.append(f"  ... and {remaining} more; use --verbose to list every one")
        return rendered
