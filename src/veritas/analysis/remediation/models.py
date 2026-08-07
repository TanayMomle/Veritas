"""The vocabulary of remediation: what goes to a model, and what comes back.

Every type here exists because the frozen core has no channel for it.
:class:`~veritas.core.models.findings.SuggestedFix` carries a location, the text
that was wrong and the text that replaces it - which is exactly right for a
report, and says nothing about *who drafted it, with which template, at what
cost*. Phase 7 must record all three, and adding them to ``SuggestedFix`` would
edit a frozen phase 0 model that three wire formats already serialise.

So a :class:`Suggestion` wraps the fix and carries the rest beside it. That is
the shape ``docs/adr/0007-cli-report-surface.md`` used for diagnostics and
``docs/adr/0009-dashboard-and-persistence.md`` used for the store: when new
output cannot ride inside a frozen model, it travels next to it.

**Two versions, not one.** :data:`PROMPT_SCHEMA_VERSION` describes the *shape* of
the payload - which sections a prompt has, in what order, and how a response must
be framed. ``PROMPT_VERSION`` (in :mod:`veritas.analysis.remediation.templates`)
describes the *wording* inside that shape. They move independently: rephrasing a
task line is not a change a parser must notice, and adding a section is.

**A prompt is one system instruction and one user turn.** There is no message
list, so there is nowhere for conversation history to accumulate: every
remediation request is independent by construction rather than by convention.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final

from veritas.core.models.findings import SuggestedFix
from veritas.shared.errors import DomainValidationError

__all__ = [
    "PROMPT_SCHEMA_VERSION",
    "Clock",
    "Completion",
    "GenerationMetadata",
    "Prompt",
    "Suggestion",
    "TokenUsage",
]

#: The shape of a prompt payload and of the response it demands. Bumped when a
#: section is added, removed or reordered, or when the response framing changes -
#: anything a parser or a provider adapter must notice. Not bumped for wording.
PROMPT_SCHEMA_VERSION: Final = "1"

#: How a generation learns what time it is. Injected for the same reason
#: :data:`veritas.analysis.pipeline.Clock` is: a test that must produce
#: byte-identical metadata twice has to be able to freeze it. Declared here
#: rather than imported so this package does not drag in the whole pipeline.
Clock = Callable[[], datetime]


@dataclass(frozen=True, slots=True)
class Prompt:
    """One request to a language model, fully rendered and versioned.

    Attributes:
        system: The instruction that fixes the model's role. Identical for every
            finding; it is where the inversion is stated - the verdict is already
            decided and the model may not revisit it.
        user: The finding, its evidence and the documentation to rewrite.
        version: The template version the wording came from.
        schema_version: The payload shape, :data:`PROMPT_SCHEMA_VERSION`.
    """

    system: str
    user: str
    version: str
    schema_version: str = PROMPT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for name, value in (
            ("system", self.system),
            ("user", self.user),
            ("version", self.version),
            ("schema_version", self.schema_version),
        ):
            if not value.strip():
                raise DomainValidationError("Prompt field must not be empty", field=name)

    def render(self) -> str:
        """Return the whole prompt as one document, for snapshots and logs."""
        return f"{self.system}\n\n{self.user}"


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """What a generation cost, when the provider says.

    Both fields are optional because not every provider reports usage, and a
    zero would claim it did. ``None`` means *not reported*.
    """

    input_tokens: int | None = None
    output_tokens: int | None = None

    def __post_init__(self) -> None:
        for name, value in (
            ("input_tokens", self.input_tokens),
            ("output_tokens", self.output_tokens),
        ):
            if value is not None and value < 0:
                raise DomainValidationError("Token counts cannot be negative", **{name: value})

    @property
    def total_tokens(self) -> int | None:
        """The sum, or ``None`` unless both sides were reported."""
        if self.input_tokens is None or self.output_tokens is None:
            return None
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True, slots=True)
class Completion:
    """What a provider returned, before anything has been made of it.

    Deliberately just text: parsing it into a patch is
    :mod:`veritas.analysis.remediation.parsing`'s job, and a provider adapter
    that understood the response format would be a second parser to keep in
    step with the templates.
    """

    text: str
    usage: TokenUsage = field(default_factory=TokenUsage)


@dataclass(frozen=True, slots=True)
class GenerationMetadata:
    """Who drafted a suggestion, how, and what it cost.

    Recorded so a reviewer reading a proposed patch six months later can tell
    which model wrote it and against which template - the two facts that decide
    whether it is worth re-running.
    """

    provider: str
    model: str
    prompt_version: str
    prompt_schema_version: str
    generated_at: datetime
    usage: TokenUsage = field(default_factory=TokenUsage)

    def __post_init__(self) -> None:
        if self.generated_at.tzinfo is None:
            raise DomainValidationError(
                "Generation timestamps must be timezone-aware", provider=self.provider
            )
        for name, value in (
            ("provider", self.provider),
            ("model", self.model),
            ("prompt_version", self.prompt_version),
            ("prompt_schema_version", self.prompt_schema_version),
        ):
            if not value.strip():
                raise DomainValidationError("Generation metadata is incomplete", field=name)


@dataclass(frozen=True, slots=True)
class Suggestion:
    """A drafted repair for one finding, and the record of how it was drafted.

    Attributes:
        finding_fingerprint: Which finding this answers. The fingerprint rather
            than the finding, because a suggestion must not be able to travel
            with a modified copy of the verdict it was drafted for.
        fix: The documentation rewrite, in the shape the report already knows.
        explanation: Why the replacement says what it says. The same text is the
            fix's rationale; it is repeated here because an explanation can be
            shown without proposing a patch, and the two are different products.
        commit_message: A one-line subject a reviewer can accept as written.
        metadata: Provider, model, template version and cost.
    """

    finding_fingerprint: str
    fix: SuggestedFix
    explanation: str
    commit_message: str
    metadata: GenerationMetadata

    def __post_init__(self) -> None:
        if not self.finding_fingerprint.strip():
            raise DomainValidationError("A suggestion must name the finding it answers")
        if not self.explanation.strip():
            raise DomainValidationError(
                "A suggestion must explain itself", location=str(self.fix.location)
            )
        if not self.commit_message.strip():
            raise DomainValidationError(
                "A suggestion must carry a commit message", location=str(self.fix.location)
            )
        if "\n" in self.commit_message:
            raise DomainValidationError(
                "A commit message is one subject line", location=str(self.fix.location)
            )
