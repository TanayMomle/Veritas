"""Finding in, prompt out - deterministically, and with nothing added.

The builder is a pure function of ``(finding, document)``. The same finding
produces the same bytes on every machine and every run, which is what makes a
prompt something a golden snapshot can pin and a reviewer can audit. Nothing
here is sampled, ordered by a set, or stamped with a time.

**The model sees what the finding already cites, and no more.** Rule id, verdict,
severity, the message the reason table rendered, the evidence, the changes, the
claim's own text, and a few lines of surrounding documentation for voice. It
never sees the repository, the symbol table, other findings, or any file the
finding does not name. A prompt that carried more would be a prompt whose output
could be about code nobody proved anything about.

**Two guards decide whether a prompt may be built at all**, and both live in
:func:`eligible` so the service and the builder cannot disagree about them: the
verdict must be ``VERIFIED_BROKEN``, and the claim must be small enough that
replacing it is an edit rather than a rewrite of the page.

The change lines duplicate a *layout* that ``veritas.cli.render.text`` and
``veritas.adapters.github.review`` also produce - never a decision. Neither is
importable from the analysis layer, and debt item 28 already records why a
shared presentation module is not worth a new layer.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from veritas.analysis.remediation.models import Prompt
from veritas.analysis.remediation.templates import (
    PROMPT_VERSION,
    RESPONSE_FORMAT,
    SYSTEM_INSTRUCTION,
    task_for,
)
from veritas.core.models.changes import SemanticChange
from veritas.core.models.documents import Document
from veritas.core.models.findings import Evidence, Finding, Verdict
from veritas.core.models.location import SourceLocation
from veritas.shared.errors import DomainValidationError

__all__ = ["MAX_CLAIM_LINES", "PromptBuilder", "eligible"]

#: How many lines of documentation one claim may span and still be repairable by
#: replacement. Beyond this the claim is a section rather than a sentence, and a
#: model asked to reproduce it would be rewriting the page - which is the edit
#: ``veritas.core.ports.remediation`` forbids widening to.
MAX_CLAIM_LINES: Final = 40

#: Lines of surrounding documentation shown for voice and markup. Enough to see
#: whether the claim sits in a table, a list or a docstring field; not enough to
#: be a second document.
DEFAULT_CONTEXT_LINES: Final = 3


def eligible(finding: Finding) -> bool:
    """Return whether a prompt may be built for ``finding``.

    Two conditions, and the first is the architecture. Only a proven break is
    remediable: an ``UNVERIFIABLE`` finding has nothing for a model to repair
    towards, and asking one to draft a fix for a claim nobody contradicted is
    how a language model acquires an opinion about whether documentation is
    wrong (``docs/adr/0001-deterministic-verification.md``).
    """
    return (
        finding.verdict is Verdict.VERIFIED_BROKEN
        and finding.claim.location.line_count <= MAX_CLAIM_LINES
    )


@dataclass(frozen=True, slots=True)
class PromptBuilder:
    """Renders the prompt for one finding. Stateless and pure.

    Attributes:
        context_lines: How many lines either side of the claim are shown.
    """

    context_lines: int = DEFAULT_CONTEXT_LINES

    def build(self, finding: Finding, document: Document) -> Prompt:
        """Return the prompt that asks for ``finding`` to be repaired.

        Args:
            finding: The proven break. Its evidence is the only permitted basis
                for the rewrite.
            document: The documentation containing the claim.

        Raises:
            DomainValidationError: If the finding is not eligible, or if
                ``document`` does not contain the claim's location. Both are
                caller errors rather than model failures, and a caller that
                paired a finding with the wrong document would otherwise get a
                confidently wrong patch.
        """
        if not eligible(finding):
            raise DomainValidationError(
                "Only a proven, bounded break may be sent to a model",
                rule_id=finding.rule_id,
                verdict=finding.verdict.value,
                lines=finding.claim.location.line_count,
            )
        original = document.excerpt(finding.claim.location)
        return Prompt(
            system=SYSTEM_INSTRUCTION,
            user=self._user(finding, document, original),
            version=PROMPT_VERSION,
        )

    def _user(self, finding: Finding, document: Document, original: str) -> str:
        """Return the payload sections, in the order the schema fixes."""
        claim = finding.claim
        sections = [
            _section(
                "FINDING",
                [
                    f"rule: {finding.rule_id}",
                    f"verdict: {finding.verdict.value}",
                    f"severity: {finding.severity.value}",
                    f"statement: {finding.message}",
                ],
            ),
            _section(
                "CLAIM",
                [
                    f"file: {claim.location.path}",
                    f"lines: {_lines(claim.location)}",
                    f"kind: {claim.kind.value}",
                    f"subject: {claim.subject}",
                ],
            ),
            _section("EVIDENCE", [_evidence(item) for item in finding.evidence]),
            _section("CAUSE", [_change(change) for change in finding.changes]),
            _section("SURROUNDING DOCUMENTATION", self._context(document, finding)),
            _section("DOCUMENTATION TO REPLACE", original.split("\n")),
            _section("TASK", [task_for(claim.kind, claim.subject)]),
            _section("RESPONSE FORMAT", RESPONSE_FORMAT.splitlines()),
        ]
        return "\n\n".join(section for section in sections if section)

    def _context(self, document: Document, finding: Finding) -> list[str]:
        """Return the numbered lines around the claim, marking the claim itself.

        File line numbers, not document-relative ones, so a docstring lifted out
        of a module still reads as the file a human would open.
        """
        location = finding.claim.location
        first = max(document.first_line, location.start_line - self.context_lines)
        last = min(document.last_line, location.end_line + self.context_lines)
        width = len(str(last))
        rendered = []
        for number in range(first, last + 1):
            text = document.lines[number - document.line_offset - 1]
            marker = ">" if location.start_line <= number <= location.end_line else " "
            rendered.append(f"{marker} {number:>{width}} | {text}")
        return rendered


def _section(title: str, lines: list[str]) -> str:
    """Return one titled block, or the empty string when it has no content.

    A section with nothing in it is omitted rather than rendered with a
    placeholder: a finding from a full scan has no cause, and a heading followed
    by nothing invites a model to explain the absence. A section that has any
    content keeps every line of it, blank ones included - the documentation
    being replaced is reproduced verbatim, and dropping its blank lines would
    hand the model a fragment it was not asked to repair.
    """
    if not any(line.strip() for line in lines):
        return ""
    return "\n".join([title, *lines])


def _lines(location: SourceLocation) -> str:
    """Return the claim's line span, as one number when it is one line."""
    if location.start_line == location.end_line:
        return str(location.start_line)
    return f"{location.start_line}-{location.end_line}"


def _evidence(evidence: Evidence) -> str:
    """Return one citation, rendered by the model that owns it."""
    return f"- {evidence.describe()} at {evidence.location}"


def _change(change: SemanticChange) -> str:
    """Return the edit that explains the contradiction."""
    subject = change.qualified_name
    if change.target is not None:
        subject = f"{subject}.{change.target}"
    return f"- {change.kind.value}: {subject}{_transition(change)}"


def _transition(change: SemanticChange) -> str:
    """Return `` (before -> after)``, with whichever side exists."""
    if change.before is None and change.after is None:
        return ""
    if change.before is None:
        return f" (-> {change.after})"
    if change.after is None:
        return f" ({change.before} ->)"
    return f" ({change.before} -> {change.after})"
