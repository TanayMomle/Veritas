"""Findings: what Veritas reports.

Three invariants make this type trustworthy, and they are enforced at
construction rather than by convention:

1. ``VERIFIED_BROKEN`` requires at least one piece of :class:`Evidence`. A
   confident verdict without a code citation is exactly the failure mode that
   makes developers mute a bot.
2. ``VERIFIED_CONSISTENT`` may not carry a suggested fix. There is nothing to
   repair.
3. :attr:`Finding.fingerprint` is derived, never supplied, and excludes line
   numbers. Re-running an analysis after unrelated edits must produce the same
   identity so a pull-request comment is updated instead of duplicated.

Verdict and severity are separate axes. Whether a statement is false is a
question about the code; how much it matters is a question about policy. Fusing
them is how linters become noisy.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

from veritas.core.models.changes import SemanticChange
from veritas.core.models.claims import Claim
from veritas.core.models.location import SourceLocation
from veritas.shared.errors import DomainValidationError
from veritas.shared.text import normalize_whitespace, stable_fingerprint

__all__ = ["Evidence", "Finding", "Severity", "SuggestedFix", "Verdict"]

#: Rule identifiers follow ``V<number>-<slug>`` so they are greppable in code,
#: in tests and in a pull-request comment, and so a suppression file can name
#: them stably.
RULE_ID_PATTERN: Final = re.compile(r"^V\d{3}-[a-z0-9]+(?:-[a-z0-9]+)*$")


class Verdict(StrEnum):
    """The truth status of a claim, and how it was established."""

    #: Contradicted by the symbol table. Deterministic, reproducible, citable.
    VERIFIED_BROKEN = "verified_broken"
    #: Heuristically suspicious - the code it describes changed - but not proven
    #: false. Never blocks; always presented as a prompt for human judgement.
    LIKELY_STALE = "likely_stale"
    #: Checked against the symbol table and found to still hold.
    VERIFIED_CONSISTENT = "verified_consistent"
    #: No rule could answer this claim. Reported so coverage gaps are visible
    #: rather than silently indistinguishable from correctness.
    UNVERIFIABLE = "unverifiable"


class Severity(StrEnum):
    """How much a finding matters."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

    @property
    def rank(self) -> int:
        """Sort weight; lower is more severe."""
        return _SEVERITY_RANK[self]


_SEVERITY_RANK: Final[dict[Severity, int]] = {
    Severity.CRITICAL: 0,
    Severity.HIGH: 1,
    Severity.MEDIUM: 2,
    Severity.LOW: 3,
}


@dataclass(frozen=True, slots=True)
class Evidence:
    """A citation from the code that supports a verdict."""

    summary: str
    location: SourceLocation
    expected: str | None = None
    actual: str | None = None

    def __post_init__(self) -> None:
        if not self.summary.strip():
            raise DomainValidationError(
                "Evidence must explain what the code shows", location=str(self.location)
            )

    def describe(self) -> str:
        """Return a one-line rendering suitable for a report."""
        if self.expected is not None and self.actual is not None:
            return f"{self.summary} (documented: {self.expected}; actual: {self.actual})"
        return self.summary


@dataclass(frozen=True, slots=True)
class SuggestedFix:
    """A proposed replacement for the documentation text that is wrong.

    The fix is always a rewrite of documentation, never of code: Veritas'
    position is that the code is the source of truth and the prose is what
    drifted.
    """

    location: SourceLocation
    original: str
    replacement: str
    rationale: str

    def __post_init__(self) -> None:
        if self.original == self.replacement:
            raise DomainValidationError(
                "A suggested fix must change the text", location=str(self.location)
            )
        if not self.rationale.strip():
            raise DomainValidationError(
                "A suggested fix must explain itself", location=str(self.location)
            )


@dataclass(frozen=True, slots=True)
class Finding:
    """A verified statement about one claim.

    Attributes:
        claim: The documentation assertion that was examined.
        verdict: What was established about it.
        severity: How much it matters. Independent of ``verdict``.
        rule_id: Which rule produced this, as ``V<number>-<slug>``.
        message: One-line explanation shown to a human.
        evidence: Code citations supporting the verdict.
        changes: The semantic changes that made the claim false or suspect.
        suggested_fix: Proposed documentation rewrite, if one was generated.
        fingerprint: Derived stable identity; do not supply.
    """

    claim: Claim
    verdict: Verdict
    severity: Severity
    rule_id: str
    message: str
    evidence: tuple[Evidence, ...] = ()
    changes: tuple[SemanticChange, ...] = ()
    suggested_fix: SuggestedFix | None = None
    fingerprint: str = field(init=False, compare=False)

    def __post_init__(self) -> None:
        if not RULE_ID_PATTERN.match(self.rule_id):
            raise DomainValidationError("Rule id must match V<number>-<slug>", rule_id=self.rule_id)
        if not self.message.strip():
            raise DomainValidationError("Finding must carry a message", rule_id=self.rule_id)
        if self.verdict is Verdict.VERIFIED_BROKEN and not self.evidence:
            raise DomainValidationError(
                "A verified break must cite the code that contradicts the claim",
                rule_id=self.rule_id,
                location=str(self.claim.location),
            )
        if self.verdict is Verdict.VERIFIED_CONSISTENT and self.suggested_fix is not None:
            raise DomainValidationError(
                "Consistent documentation has nothing to fix", rule_id=self.rule_id
            )
        if self.verdict is Verdict.VERIFIED_BROKEN and not self.claim.is_deterministic:
            raise DomainValidationError(
                "Only deterministically verifiable claims may be reported as broken",
                rule_id=self.rule_id,
                claim_kind=self.claim.kind.value,
            )
        object.__setattr__(
            self,
            "fingerprint",
            stable_fingerprint((self.rule_id, *self.claim.identity)),
        )

    @property
    def is_actionable(self) -> bool:
        """Whether this finding asks a human to change something."""
        return self.verdict in {Verdict.VERIFIED_BROKEN, Verdict.LIKELY_STALE}

    @property
    def sort_key(self) -> tuple[int, int, str, int]:
        """Ordering key: most severe and most certain first, then by location."""
        return (
            self.severity.rank,
            _VERDICT_RANK[self.verdict],
            str(self.claim.location.path),
            self.claim.location.start_line,
        )

    def summarize(self) -> str:
        """Return a single line combining location, message and evidence."""
        detail = "; ".join(item.describe() for item in self.evidence)
        headline = f"{self.claim.location} {self.rule_id} {normalize_whitespace(self.message)}"
        return f"{headline} - {detail}" if detail else headline


_VERDICT_RANK: Final[dict[Verdict, int]] = {
    Verdict.VERIFIED_BROKEN: 0,
    Verdict.LIKELY_STALE: 1,
    Verdict.UNVERIFIABLE: 2,
    Verdict.VERIFIED_CONSISTENT: 3,
}
