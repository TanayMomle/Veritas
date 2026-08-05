"""What a rule returns: a conclusion, or a stated refusal to reach one.

A rule never builds a :class:`~veritas.core.models.findings.Finding`. It returns
an :class:`Outcome`, and the verdict is read off the :class:`Reason` rather than
chosen alongside it - so a rule cannot report a contradiction under a reason that
means agreement, and the pairing is checked once here instead of in eight rules.

Three shapes, and the third is the one that matters:

``broken``
    The head symbol table contradicts the claim. Evidence is mandatory, and the
    semantic changes that explain *how* it became false are attached when a base
    revision recorded any. On a full scan there are none, and the verdict stands
    on the state evidence alone.

``consistent``
    The claim was checked and still holds.

``abstained``
    Nothing deterministic could be concluded. It carries no verdict, and the
    engine renders it as ``UNVERIFIABLE`` - which is why an abstention must
    still carry a reason. Silence that does not say why it is silent is
    indistinguishable from correctness, and that is the failure ADR 0004 spends
    its whole diagnostics apparatus preventing.

Changes may only ride on a contradiction. They are the explanation of a verdict,
never a substitute for one, and attaching them to an abstention would suggest a
finding was almost made.
"""

from __future__ import annotations

from dataclasses import dataclass

from veritas.analysis.verification.reasons import Reason
from veritas.core.models.changes import SemanticChange
from veritas.core.models.findings import Evidence, Verdict
from veritas.shared.errors import DomainValidationError

__all__ = ["Outcome"]


@dataclass(frozen=True, slots=True)
class Outcome:
    """One rule's answer about one claim.

    Attributes:
        reason: What was concluded, and the operands behind it. The verdict is
            derived from this, never supplied separately.
        evidence: Code citations. Mandatory for a contradiction.
        changes: The semantic changes that explain the contradiction. Empty on a
            full scan, and empty whenever the diff recorded nothing relevant.
    """

    reason: Reason
    evidence: tuple[Evidence, ...] = ()
    changes: tuple[SemanticChange, ...] = ()

    def __post_init__(self) -> None:
        if self.verdict is Verdict.VERIFIED_BROKEN and not self.evidence:
            raise DomainValidationError(
                "A contradiction must cite the code that contradicts the claim",
                reason=self.reason.code.value,
            )
        if self.verdict is not Verdict.VERIFIED_BROKEN and self.changes:
            raise DomainValidationError(
                "Semantic changes explain a contradiction and may not ride on any other outcome",
                reason=self.reason.code.value,
            )

    @classmethod
    def broken(
        cls,
        reason: Reason,
        *,
        evidence: tuple[Evidence, ...],
        changes: tuple[SemanticChange, ...] = (),
    ) -> Outcome:
        """Return a contradiction, checking the reason means one."""
        return cls(
            reason=_expecting(reason, Verdict.VERIFIED_BROKEN),
            evidence=evidence,
            changes=changes,
        )

    @classmethod
    def consistent(cls, reason: Reason, *, evidence: tuple[Evidence, ...] = ()) -> Outcome:
        """Return an agreement, checking the reason means one."""
        return cls(reason=_expecting(reason, Verdict.VERIFIED_CONSISTENT), evidence=evidence)

    @classmethod
    def abstained(cls, reason: Reason, *, evidence: tuple[Evidence, ...] = ()) -> Outcome:
        """Return a refusal to conclude, checking the reason is an abstention."""
        return cls(reason=_expecting(reason, None), evidence=evidence)

    @property
    def verdict(self) -> Verdict | None:
        """The verdict this outcome carries, or ``None`` for an abstention."""
        return self.reason.verdict

    @property
    def is_decided(self) -> bool:
        """Whether the rule reached a verdict."""
        return self.verdict is not None


def _expecting(reason: Reason, verdict: Verdict | None) -> Reason:
    """Return ``reason`` if it belongs to ``verdict``, else raise."""
    if reason.verdict is not verdict:
        raise DomainValidationError(
            "Reason does not belong to the outcome it was used for",
            reason=reason.code.value,
            declares=reason.verdict.value if reason.verdict is not None else "abstention",
            used_as=verdict.value if verdict is not None else "abstention",
        )
    return reason
