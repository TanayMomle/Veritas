"""The check run: the thing that gates a merge, and the thing that summarises.

Two responsibilities, both pure.

**The conclusion.** It is read off :attr:`AnalysisReport.broken` and nothing
else, which is the same policy - and the same single input -
:func:`veritas.cli.commands.analyze._exit_code` uses for the exit code. Written
twice because the layer rule forbids the adapter importing the CLI; identical
because both derive from one property of one model, and pinned by a test that
runs them side by side. There is deliberately no severity gate and no gate on
``LIKELY_STALE``: severity is policy, the verdict is fact, and fusing them lets a
repository turn a proven contradiction into a warning by editing one map
(``docs/adr/0001-deterministic-verification.md``).

**The summary.** Counters first, then the findings a reviewer must act on, then
what could not be checked. The order is the terminal renderer's, for the reason
the terminal renderer has it: "zero findings" means nothing without the
denominator, and a run that failed to parse half a repository looks identical to
a clean one until the diagnostics are shown.

A check run's output has hard size limits, so the summary is bounded. What is
dropped is said out loud rather than truncated silently - a summary that ends
mid-sentence is how a reader concludes there was nothing more to see.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from veritas.adapters.github.review import body_for
from veritas.analysis.diagnostics import Diagnostic
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.core.models.analysis import AnalysisReport
from veritas.core.models.findings import Finding, Verdict

__all__ = [
    "CHECK_RUN_NAME",
    "CheckConclusion",
    "CheckRunRenderer",
    "CheckRunRequest",
    "conclusion_for",
]

#: What the check run is called. Stable, because GitHub keys a re-run and the
#: branch-protection rule that requires it on this exact string.
CHECK_RUN_NAME: Final = "veritas"

#: GitHub caps ``output.text`` at 65535 characters. The budget below leaves room
#: for the notice that says what was left out.
_TEXT_BUDGET: Final = 60_000

#: How many findings the summary lists before it starts counting instead. A
#: reviewer does not read the hundredth, and the check run is not the report -
#: the JSON one is, and it is never filtered.
_MAX_LISTED: Final = 50

#: How many diagnostics are listed before the rest are counted.
_MAX_DIAGNOSTICS: Final = 20

_STAT_LABELS: Final[tuple[tuple[str, str], ...]] = (
    ("files_scanned", "files scanned"),
    ("files_skipped", "files skipped"),
    ("parse_failures", "parse failures"),
    ("symbols_indexed", "symbols indexed"),
    ("documents_scanned", "documents scanned"),
    ("claims_extracted", "claims extracted"),
)

_VERDICT_LABELS: Final[tuple[tuple[Verdict, str], ...]] = (
    (Verdict.VERIFIED_BROKEN, "verified broken"),
    (Verdict.LIKELY_STALE, "likely stale"),
    (Verdict.UNVERIFIABLE, "unverifiable"),
    (Verdict.VERIFIED_CONSISTENT, "verified consistent"),
)


class CheckConclusion(StrEnum):
    """How a check run ended, in GitHub's vocabulary."""

    #: Documentation was analysed and nothing was proven wrong.
    SUCCESS = "success"
    #: Documentation was proven wrong. The only conclusion that gates a merge.
    FAILURE = "failure"
    #: Analysed and reported without gating, for a repository that wants the
    #: comments and not the veto. The analogue of ``--fail-on none``.
    NEUTRAL = "neutral"
    #: The analysis itself did not complete. Not a statement about the
    #: documentation, and never to be confused with one.
    CANCELLED = "cancelled"


def conclusion_for(report: AnalysisReport, *, gating: bool = True) -> CheckConclusion:
    """Return how the check run should end.

    Args:
        report: The finished report. Only :attr:`AnalysisReport.broken` is read.
        gating: Whether a proven break may fail the check. ``False`` reports
            without blocking.
    """
    if not gating:
        return CheckConclusion.NEUTRAL
    return CheckConclusion.FAILURE if report.broken else CheckConclusion.SUCCESS


@dataclass(frozen=True, slots=True)
class CheckRunRequest:
    """Everything needed to create or complete one check run.

    A data object rather than a call, so what would be sent is assertable
    without a network and pinnable by a snapshot.

    Attributes:
        head_sha: The commit the check run reports on.
        conclusion: How it ended, or ``None`` for a run still in progress.
        title: The one line shown beside the check on the pull request.
        summary: Short Markdown, shown when the check is expanded.
        text: The long Markdown body, bounded.
        name: The check run's name.
    """

    head_sha: str
    conclusion: CheckConclusion | None
    title: str
    summary: str
    text: str = ""
    name: str = CHECK_RUN_NAME


@dataclass(frozen=True, slots=True)
class CheckRunRenderer:
    """Turns an outcome into the check run that reports it. Pure."""

    gating: bool = True

    def completed(
        self, outcome: AnalysisOutcome, head_sha: str, *, uncommented: Sequence[Finding] = ()
    ) -> CheckRunRequest:
        """Return the finished check run for ``outcome``.

        Args:
            outcome: The report and everything that could not be analysed.
            head_sha: The commit under review.
            uncommented: Actionable findings that could not be attached to a
                line of the diff. Listed here in full, because a finding nobody
                is shown is a finding that may as well not exist.
        """
        report = outcome.report
        return CheckRunRequest(
            head_sha=head_sha,
            conclusion=conclusion_for(report, gating=self.gating),
            title=_title(report),
            summary=_summary(report, outcome.diagnostics),
            text=_text(uncommented, outcome.diagnostics),
        )

    def in_progress(self, head_sha: str) -> CheckRunRequest:
        """Return the check run that says an analysis has started."""
        return CheckRunRequest(
            head_sha=head_sha,
            conclusion=None,
            title="Analysing documentation",
            summary="Veritas is checking whether this pull request's documentation is still true.",
        )

    def failed(self, head_sha: str, reason: str) -> CheckRunRequest:
        """Return the check run that says the analysis did not finish.

        ``CANCELLED`` rather than ``FAILURE``: a failed analysis is not a
        statement about the documentation, and a check that says "broken" when
        it means "I crashed" is how a team learns to ignore it.
        """
        return CheckRunRequest(
            head_sha=head_sha,
            conclusion=CheckConclusion.CANCELLED,
            title="Analysis did not complete",
            summary=f"Veritas could not analyse this pull request.\n\n> {reason}",
        )


def _title(report: AnalysisReport) -> str:
    """Return the one line shown beside the check."""
    broken = len(report.broken)
    if broken == 0:
        return "No documentation was proven wrong"
    return f"{broken} documentation claim{'' if broken == 1 else 's'} proven wrong"


def _summary(report: AnalysisReport, diagnostics: Sequence[Diagnostic]) -> str:
    """Return the counters, which come before findings for the usual reason."""
    lines = [
        f"`{report.target}` · {report.duration_seconds:.2f}s",
        "",
        "| | |",
        "| --- | ---: |",
        *(f"| {label} | {int(getattr(report.stats, name))} |" for name, label in _STAT_LABELS),
        *(
            f"| {label} | {report.verdict_counts[verdict]} |"
            for verdict, label in _VERDICT_LABELS
        ),
    ]
    if diagnostics:
        count = len(diagnostics)
        lines.extend(
            [
                "",
                f"**Coverage was reduced: {count} diagnostic{'' if count == 1 else 's'}.** "
                "Anything they name was not checked, which is not the same as being correct.",
            ]
        )
    return "\n".join(lines)


def _text(uncommented: Sequence[Finding], diagnostics: Sequence[Diagnostic]) -> str:
    """Return the long body: findings with nowhere to go, then coverage gaps."""
    sections: list[str] = []
    if uncommented:
        sections.append(_uncommented_section(uncommented))
    if diagnostics:
        sections.append(_diagnostics_section(diagnostics))
    body = "\n\n".join(sections)
    if len(body) <= _TEXT_BUDGET:
        return body
    return (
        f"{_whole_lines(body, _TEXT_BUDGET)}\n\n"
        f"_This summary was truncated at {_TEXT_BUDGET} characters. "
        f"Run `veritas analyze --format json` for the whole report._"
    )


def _whole_lines(body: str, budget: int) -> str:
    """Return at most ``budget`` characters of ``body``, ending at a line break.

    Cutting mid-line is how a truncation notice disappears. Every comment body
    ends in an HTML comment carrying its fingerprint, so a cut inside one leaves
    an unterminated ``<!--`` that swallows everything after it - including the
    sentence saying the summary was truncated. Ending on a line boundary cannot
    split a marker, because a marker is a whole line.
    """
    cut = body[:budget]
    boundary = cut.rfind("\n")
    return cut if boundary < 0 else cut[:boundary]


def _uncommented_section(findings: Sequence[Finding]) -> str:
    """Return the findings that could not be attached to a line of the diff."""
    shown = findings[:_MAX_LISTED]
    lines = [
        "## Findings outside this diff",
        "",
        "These are about files the pull request did not change, so they could not be "
        "commented on inline.",
        "",
    ]
    for finding in shown:
        lines.extend([f"### `{finding.claim.location}`", "", body_for(finding), ""])
    withheld = len(findings) - len(shown)
    if withheld:
        lines.append(f"_{withheld} further findings were not listed._")
    return "\n".join(lines).rstrip()


def _diagnostics_section(diagnostics: Sequence[Diagnostic]) -> str:
    """Return what could not be analysed, and where."""
    shown = diagnostics[:_MAX_DIAGNOSTICS]
    lines = ["## Coverage gaps", ""]
    lines.extend(f"- `{_where(item)}` **{item.code.value}** — {item.message}" for item in shown)
    withheld = len(diagnostics) - len(shown)
    if withheld:
        lines.extend(["", f"_{withheld} further diagnostics were not listed._"])
    return "\n".join(lines)


def _where(diagnostic: Diagnostic) -> str:
    """Return where a diagnostic points, or what it is about when it points nowhere."""
    if diagnostic.location is not None:
        return str(diagnostic.location)
    return diagnostic.subject or "repository"
