"""The report a human reads.

Every line is read off the report; nothing is computed here. A renderer that
derived a verdict, a severity or a count would be a second implementation of the
engine, and the two would disagree eventually - on exactly the run where it
mattered.

Three decisions shape the layout.

**Counters come before findings.** "Zero findings" is meaningless without them:
it could mean the documentation is honest, or that one file parsed.

**Abstentions are counted, not listed.** On real documentation ``UNVERIFIABLE``
outnumbers everything else, and printing all of it trains a reader to skim.
Their number is always shown, and ``--verbose`` prints every one, so the coverage
record stays reachable rather than being quietly dropped.

**No colour.** Output is identical whether or not it is a terminal, which is what
makes a snapshot test worth having and a build log readable.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from veritas import __version__
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.cli.options import Verbosity
from veritas.cli.render.diagnostics import DiagnosticsRenderer
from veritas.core.models.analysis import AnalysisReport, AnalysisStats
from veritas.core.models.changes import SemanticChange
from veritas.core.models.findings import Evidence, Finding, Verdict
from veritas.shared.text import normalize_whitespace

__all__ = ["TextRenderer"]

#: Width of the ``documented:`` / ``actual:`` / ``because:`` label column.
_LABEL_WIDTH = 12
#: Width of the counter label column in the summary blocks.
_COUNT_WIDTH = 22

_VERDICT_LABELS: tuple[tuple[Verdict, str], ...] = (
    (Verdict.VERIFIED_BROKEN, "verified broken"),
    (Verdict.LIKELY_STALE, "likely stale"),
    (Verdict.UNVERIFIABLE, "unverifiable"),
    (Verdict.VERIFIED_CONSISTENT, "verified consistent"),
)

_STAT_LABELS: tuple[tuple[str, str], ...] = (
    ("files_scanned", "files scanned"),
    ("files_skipped", "files skipped"),
    ("parse_failures", "parse failures"),
    ("symbols_indexed", "symbols indexed"),
    ("documents_scanned", "documents scanned"),
    ("claims_extracted", "claims extracted"),
)


@dataclass(frozen=True, slots=True)
class TextRenderer:
    """Renders an outcome for a human."""

    verbosity: Verbosity = Verbosity.NORMAL
    diagnostics: DiagnosticsRenderer = field(default_factory=DiagnosticsRenderer)

    def render(self, outcome: AnalysisOutcome) -> str:
        """Return the whole report as text, newline-terminated."""
        if self.verbosity is Verbosity.QUIET:
            return _joined(_blocks(_finding(item) for item in outcome.report.actionable))

        report = outcome.report
        sections: list[list[str]] = [
            [f"veritas {__version__}  {report.target}"],
            _statistics(report.stats),
            _summary(report),
            *_findings(report, verbose=self.verbosity is Verbosity.VERBOSE),
            self.diagnostics.lines(outcome.diagnostics),
            [_footer(report)],
        ]
        return _joined(_blocks(sections))


def _statistics(stats: AnalysisStats) -> list[str]:
    """Return the coverage counters."""
    counters = ((label, int(getattr(stats, name))) for name, label in _STAT_LABELS)
    return ["Repository", *_counts(counters)]


def _summary(report: AnalysisReport) -> list[str]:
    """Return the verdict tally, and the severities behind it."""
    tally = ((label, report.verdict_counts[verdict]) for verdict, label in _VERDICT_LABELS)
    lines = ["Findings", *_counts(tally)]
    severities = ", ".join(
        f"{severity.value} {count}" for severity, count in report.severity_counts.items() if count
    )
    if severities:
        lines.append(f"  {'by severity':<{_COUNT_WIDTH}}{severities}")
    return lines


def _findings(report: AnalysisReport, *, verbose: bool) -> list[list[str]]:
    """Return one block per finding, and a note about any that were not shown."""
    shown = report.findings if verbose else report.actionable
    if not shown:
        return [] if verbose else [["No documentation was proven wrong."]]
    blocks = [_finding(finding) for finding in shown]
    withheld = len(report.findings) - len(shown)
    if withheld:
        blocks.append([f"{withheld} further findings were not shown; use --verbose"])
    return blocks


def _finding(finding: Finding) -> list[str]:
    """Return one finding: where, which rule, what it says, and why."""
    headline = (
        f"{finding.claim.location}  {finding.rule_id}  {normalize_whitespace(finding.message)}"
    )
    return [
        headline,
        *(line for item in finding.evidence for line in _evidence(item)),
        *(_change(change) for change in finding.changes),
    ]


def _evidence(evidence: Evidence) -> list[str]:
    """Return the citation, in the two-line form when both sides are known."""
    if evidence.expected is not None and evidence.actual is not None:
        return [
            _labelled("documented:", evidence.expected),
            _labelled("actual:", f"{evidence.actual}  {evidence.location}"),
        ]
    return [_labelled("evidence:", f"{evidence.summary}  {evidence.location}")]


def _change(change: SemanticChange) -> str:
    """Return the edit that explains a contradiction."""
    subject = change.qualified_name
    if change.target is not None:
        subject = f"{subject}.{change.target}"
    return _labelled("because:", f"{change.kind.value}: {subject}{_transition(change)}")


def _transition(change: SemanticChange) -> str:
    """Return ``(before -> after)``, with whichever side exists."""
    if change.before is None and change.after is None:
        return ""
    if change.before is None:
        return f" (-> {change.after})"
    if change.after is None:
        return f" ({change.before} ->)"
    return f" ({change.before} -> {change.after})"


def _footer(report: AnalysisReport) -> str:
    """Return the one-line tally a build log is read for."""
    counts = report.verdict_counts
    return (
        f"{counts[Verdict.VERIFIED_BROKEN]} broken, "
        f"{counts[Verdict.LIKELY_STALE]} stale, "
        f"{counts[Verdict.UNVERIFIABLE]} unverifiable, "
        f"{counts[Verdict.VERIFIED_CONSISTENT]} consistent "
        f"in {report.duration_seconds:.2f}s"
    )


def _counts(entries: Iterable[tuple[str, int]]) -> list[str]:
    """Return aligned ``label  value`` lines."""
    return [f"  {label:<{_COUNT_WIDTH}}{value:>5}" for label, value in entries]


def _labelled(label: str, value: str) -> str:
    """Return an indented ``label value`` line in the citation column."""
    return f"  {label:<{_LABEL_WIDTH}}{value}"


def _blocks(sections: Iterable[Sequence[str]]) -> list[str]:
    """Return non-empty sections joined by one blank line."""
    lines: list[str] = []
    for section in sections:
        if not section:
            continue
        if lines:
            lines.append("")
        lines.extend(section)
    return lines


def _joined(lines: Sequence[str]) -> str:
    """Return ``lines`` as newline-terminated text, or nothing when empty."""
    return "".join(f"{line}\n" for line in lines)
