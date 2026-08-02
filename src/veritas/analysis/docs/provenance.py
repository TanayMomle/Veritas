"""Why a claim was extracted, recorded beside the claim.

A developer must always be able to answer "why was this claim extracted?" from
deterministic evidence alone. :class:`ClaimProvenance` is that answer: the rule
that fired, the confidence band it declares, and the structured observations it
made.

Provenance lives in the analysis layer rather than on
:class:`~veritas.core.models.Claim`, for the same reason
:class:`~veritas.analysis.diagnostics.Diagnostic` does: it describes the *act of
extracting*, not the assertion documentation made. A verification rule is a pure
function of ``(claim, context)`` and must not be able to consult how confidently
a claim was read - that would make a verdict depend on an extractor's opinion,
which ``docs/adr/0001-deterministic-verification.md`` forbids.

Evidence entries are ``key=value`` strings rather than prose, so a rationale can
be grepped, asserted in a test, and rendered without a template per rule.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from veritas.analysis.diagnostics import Diagnostic
from veritas.analysis.docs.confidence import CONFIDENCE_BANDS
from veritas.core.models.analysis import AnalysisStats
from veritas.core.models.claims import Claim, ClaimKind, ClaimSet
from veritas.shared.errors import DomainValidationError

__all__ = [
    "EXTRACTION_RULE_PATTERN",
    "ClaimIdentity",
    "ClaimProvenance",
    "ExtractedClaim",
    "ExtractionOutput",
    "ExtractionResult",
    "note",
]

#: Extraction rules are named, not numbered: ``markdown.interface-call``. They
#: are internal to this layer and never appear in a finding, so they need to be
#: greppable rather than stable across renumbering the way ``V001-...`` is.
EXTRACTION_RULE_PATTERN: Final = re.compile(r"^[a-z]+(?:\.[a-z0-9]+(?:-[a-z0-9]+)*)+$")

_EVIDENCE_PATTERN: Final = re.compile(r"^[a-z_]+=\S.*$")

#: :attr:`~veritas.core.models.Claim.identity` - path, kind, subject, and the
#: whitespace-normalised text, with line numbers deliberately excluded.
ClaimIdentity = tuple[str, str, str, str]


def note(key: str, value: object) -> str:
    """Return one evidence entry.

    Args:
        key: What was observed, in ``snake_case``: ``construct``, ``subject``,
            ``anchor``.
        value: The observation. Rendered with :func:`str`, so it must be small
            and stable across runs.
    """
    return f"{key}={value}"


@dataclass(frozen=True, slots=True)
class ClaimProvenance:
    """The deterministic evidence behind one extracted claim.

    Attributes:
        claim_identity: The claim this describes, identified the same
            line-independent way findings are fingerprinted.
        rule: Dotted name of the extraction rule that fired.
        confidence: The band the rule declares. Must be one of
            :data:`~veritas.analysis.docs.confidence.CONFIDENCE_BANDS`.
        evidence: Ordered ``key=value`` observations, most specific last.
    """

    claim_identity: ClaimIdentity
    rule: str
    confidence: float
    evidence: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not EXTRACTION_RULE_PATTERN.match(self.rule):
            raise DomainValidationError(
                "Extraction rule names must be dotted lowercase slugs", rule=self.rule
            )
        if self.confidence not in CONFIDENCE_BANDS:
            raise DomainValidationError(
                "Confidence must be a declared band",
                rule=self.rule,
                confidence=self.confidence,
                bands=sorted(CONFIDENCE_BANDS),
            )
        malformed = [entry for entry in self.evidence if not _EVIDENCE_PATTERN.match(entry)]
        if malformed:
            raise DomainValidationError(
                "Evidence entries must be key=value pairs", rule=self.rule, entries=malformed
            )

    @property
    def rationale(self) -> str:
        """Return the one-line explanation shown to a developer."""
        if not self.evidence:
            return f"Extracted by {self.rule}."
        return f"Extracted by {self.rule} from {', '.join(self.evidence)}."


@dataclass(frozen=True, slots=True)
class ExtractedClaim:
    """A claim together with the reason it exists."""

    claim: Claim
    provenance: ClaimProvenance

    def __post_init__(self) -> None:
        if self.provenance.claim_identity != self.claim.identity:
            raise DomainValidationError(
                "Provenance describes a different claim",
                claim=str(self.claim.location),
                rule=self.provenance.rule,
            )
        if self.claim.confidence != self.provenance.confidence:
            raise DomainValidationError(
                "Claim and provenance disagree about confidence",
                rule=self.provenance.rule,
                claim=self.claim.confidence,
                provenance=self.provenance.confidence,
            )


@dataclass(frozen=True, slots=True)
class ExtractionOutput:
    """What one extractor produced from one document.

    Diagnostics travel with the claims because an extractor that recognised a
    construct and then declined to claim anything about it has reduced coverage,
    and ADR 0004 requires that to be said out loud rather than dropped.
    """

    claims: tuple[ExtractedClaim, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()

    @classmethod
    def of(
        cls,
        claims: Iterable[ExtractedClaim | None] = (),
        diagnostics: Iterable[Diagnostic] = (),
    ) -> ExtractionOutput:
        """Return an output, dropping the ``None`` a skipped claim yields."""
        return cls(
            claims=tuple(claim for claim in claims if claim is not None),
            diagnostics=tuple(diagnostics),
        )

    def merged(self, other: ExtractionOutput) -> ExtractionOutput:
        """Return the concatenation of two outputs, order preserved."""
        return ExtractionOutput(
            claims=self.claims + other.claims,
            diagnostics=self.diagnostics + other.diagnostics,
        )


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    """Every claim one run extracted, with its evidence and its gaps.

    Attributes:
        claims: The claims, ordered by location then kind.
        provenance: One record per claim, in the same order.
        diagnostics: Constructs that could have produced a claim and did not.
        stats: Coverage counters for the run.
    """

    claims: ClaimSet = field(default_factory=ClaimSet)
    provenance: tuple[ClaimProvenance, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()
    stats: AnalysisStats = field(default_factory=AnalysisStats)
    _by_identity: Mapping[ClaimIdentity, ClaimProvenance] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "_by_identity",
            MappingProxyType({item.claim_identity: item for item in self.provenance}),
        )

    @classmethod
    def build(
        cls,
        outputs: Iterable[ExtractionOutput],
        *,
        stats: AnalysisStats | None = None,
        diagnostics: Sequence[Diagnostic] = (),
    ) -> ExtractionResult:
        """Return a result over ``outputs``, deduplicated and ordered.

        Two extractions of the same assertion about the same subject in the same
        file are one claim: :attr:`~veritas.core.models.Claim.identity` excludes
        line numbers precisely so that repeating a sentence cannot produce two
        findings. The first occurrence in document order wins, which is what
        makes the result stable across runs.
        """
        collected: list[Diagnostic] = list(diagnostics)
        unique: dict[ClaimIdentity, ExtractedClaim] = {}
        for output in outputs:
            for item in output.claims:
                unique.setdefault(item.claim.identity, item)
            collected.extend(output.diagnostics)

        ordered = sorted(
            _without_subsumed_existence(unique.values()),
            key=lambda item: (*item.claim.location.sort_key, item.claim.kind, item.provenance.rule),
        )
        counted = AnalysisStats() if stats is None else stats
        return cls(
            claims=ClaimSet(claims=tuple(item.claim for item in ordered)),
            provenance=tuple(item.provenance for item in ordered),
            diagnostics=tuple(sorted(collected, key=lambda item: item.sort_key)),
            stats=AnalysisStats(
                files_scanned=counted.files_scanned,
                files_skipped=counted.files_skipped,
                parse_failures=counted.parse_failures,
                symbols_indexed=counted.symbols_indexed,
                documents_scanned=counted.documents_scanned,
                claims_extracted=len(ordered),
            ),
        )

    def explain(self, claim: Claim) -> ClaimProvenance | None:
        """Return the evidence behind ``claim``, or ``None`` if it is not ours."""
        return self._by_identity.get(claim.identity)

    def __len__(self) -> int:
        return len(self.claims)


def _without_subsumed_existence(items: Iterable[ExtractedClaim]) -> list[ExtractedClaim]:
    """Drop existence claims that a stronger claim already implies.

    "``Client.fetch`` exists" adds nothing beside "``Client.fetch`` takes these
    parameters" written on the same line: the second cannot hold unless the
    first does. Two rules recognising one sentence is how a documentation
    checker ends up posting two comments about it, and the second one is what
    teaches a reviewer to skim the first.
    """
    collected = list(items)
    asserted = {
        (str(item.claim.location.path), item.claim.location.start_line, item.claim.subject)
        for item in collected
        if item.claim.kind is not ClaimKind.SYMBOL_EXISTS
    }
    return [
        item
        for item in collected
        if item.claim.kind is not ClaimKind.SYMBOL_EXISTS
        or (str(item.claim.location.path), item.claim.location.start_line, item.claim.subject)
        not in asserted
    ]
