"""The remediation stage: a proven break in, a reviewable patch out.

This is the whole of what a language model is permitted to do in Veritas, and
the ordering is the reason it is permitted at all
(``docs/adr/0001-deterministic-verification.md``). The verdict arrived first,
from a symbol table. The model is handed that verdict, the evidence behind it and
the sentence that has to change, and it writes the replacement text. It has no
channel through which to alter a finding: it is given one, it returns text, and
the text is checked against the finding before it becomes anything.

**Four checks stand between a completion and a suggestion**, and each one exists
because the alternative is a confident wrong patch:

1. the finding must be a proven, bounded break (:func:`~…builder.eligible`);
2. the answer must parse into three complete blocks, or it is discarded;
3. the replacement must actually differ from the text it replaces;
4. the replacement must be an edit rather than a new page.

What the model never chooses is *where* the patch applies.
:attr:`~veritas.core.models.findings.SuggestedFix.location` is the claim's own
location and :attr:`~veritas.core.models.findings.SuggestedFix.original` is the
document's own excerpt at it - both read off the finding, neither read out of the
answer. A model that returned text for a different span cannot move the edit,
because it was never asked where the edit goes.

:class:`RemediationService` satisfies the frozen
:class:`~veritas.core.ports.remediation.FixGenerator` port so a report can carry
a fix through the surfaces that already serialise one. :meth:`draft` is the
richer call: it returns the same fix plus the explanation, the commit message and
the generation record, none of which ``SuggestedFix`` has a field for.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Final

from veritas.analysis.remediation.builder import PromptBuilder, eligible
from veritas.analysis.remediation.models import (
    Clock,
    GenerationMetadata,
    Suggestion,
)
from veritas.analysis.remediation.parsing import DraftedPatch, parse_completion
from veritas.analysis.remediation.provider import LlmProvider
from veritas.analysis.remediation.templates import PROMPT_VERSION
from veritas.core.models.documents import Document
from veritas.core.models.findings import Finding, SuggestedFix
from veritas.core.ports.remediation import FixGenerator
from veritas.shared.text import normalize_whitespace

__all__ = ["MAX_ADDED_LINES", "RemediationService"]

#: How many lines longer than the text it replaces a patch may be. A correction
#: to a sentence is a sentence; an answer twenty lines longer than the claim is a
#: model that decided to write documentation, which is the widening
#: ``veritas.core.ports.remediation`` forbids.
MAX_ADDED_LINES: Final = 5


def _utc_now() -> datetime:
    """Return the current instant, timezone-aware as the metadata requires."""
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class RemediationService(FixGenerator):
    """Drafts documentation repairs for findings that are already proven wrong.

    Attributes:
        provider: Where completions come from. Injected, so the whole stage runs
            in a unit test with no network and no key.
        builder: How a finding becomes a prompt.
        clock: Where ``generated_at`` comes from.
    """

    provider: LlmProvider
    builder: PromptBuilder = field(default_factory=PromptBuilder)
    # ``slots=True`` stores the default on ``__init__`` rather than on the class,
    # so a plain function here is called, never bound as a method.
    clock: Clock = field(default=_utc_now)

    @property
    def name(self) -> str:
        """Stable identifier of the generator, recorded on each report."""
        identity = self.provider.identity
        return f"llm:{identity.name}:{identity.model}"

    def generate(self, finding: Finding, document: Document) -> SuggestedFix | None:
        """Return a proposed rewrite, or ``None`` if none can be made safely.

        The :class:`~veritas.core.ports.remediation.FixGenerator` call. It is a
        projection of :meth:`draft`, not a second code path - the explanation,
        the commit message and the generation record are computed either way and
        discarded here, because the port has nowhere to put them.

        Raises:
            IntegrationError: If the provider fails. Remediation is best-effort:
                losing a fix degrades a report, it does not invalidate a verdict.
        """
        drafted = self.draft(finding, document)
        return None if drafted is None else drafted.fix

    def draft(self, finding: Finding, document: Document) -> Suggestion | None:
        """Return the full suggestion for ``finding``, or ``None``.

        Args:
            finding: The proven break to repair.
            document: The documentation containing its claim.

        Raises:
            IntegrationError: If the provider could not be reached or answered
                unreadably.
            DomainValidationError: If ``document`` does not contain the claim.
                A caller that paired the two wrongly would otherwise receive a
                patch for text nobody looked at.
        """
        if not eligible(finding):
            return None
        original = document.excerpt(finding.claim.location)
        prompt = self.builder.build(finding, document)
        completion = self.provider.complete(prompt)
        drafted = parse_completion(completion.text)
        if drafted is None or not _repairs(original, drafted):
            return None

        identity = self.provider.identity
        return Suggestion(
            finding_fingerprint=finding.fingerprint,
            fix=SuggestedFix(
                location=finding.claim.location,
                original=original,
                replacement=drafted.replacement,
                rationale=drafted.explanation,
            ),
            explanation=drafted.explanation,
            commit_message=drafted.commit_message,
            metadata=GenerationMetadata(
                provider=identity.name,
                model=identity.model,
                prompt_version=PROMPT_VERSION,
                prompt_schema_version=prompt.schema_version,
                generated_at=self.clock(),
                usage=completion.usage,
            ),
        )


def _repairs(original: str, drafted: DraftedPatch) -> bool:
    """Return whether ``drafted`` is a bounded edit of ``original``.

    Two questions. Did anything change - compared with whitespace collapsed, so
    a reflowed line that says the same thing is correctly recognised as no
    change and never reaches a reviewer as a diff with nothing in it. And is the
    result still an edit, rather than a page the model decided to write instead.
    """
    if normalize_whitespace(original) == normalize_whitespace(drafted.replacement):
        return False
    return _lines(drafted.replacement) <= _lines(original) + MAX_ADDED_LINES


def _lines(text: str) -> int:
    """Return the number of lines ``text`` occupies."""
    return len(text.split("\n"))
