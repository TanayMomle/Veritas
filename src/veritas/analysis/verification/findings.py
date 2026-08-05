"""Turning an outcome into the finding a human reads.

One object assembles every finding the engine produces, for two reasons.

**Severity is policy, not judgement.** Whether a statement is false is a question
about the code; how much it matters is a question about what breaks when a reader
believes it. Fusing the two is how a linter becomes noisy, so severity is read
from :data:`BROKEN_SEVERITY` here rather than chosen by the rule that found the
contradiction. A rule cannot make its own findings louder.

**A rule cannot construct a Finding.** Everything a rule can say goes through
:class:`Outcome`, and everything a finding says is derived from it: the verdict
from the reason, the message from the reason's template, the evidence and the
changes verbatim. The invariants ``Finding`` enforces at construction are
therefore reached only by this path, and there is no way for a rule to route
around them.

``UNVERIFIABLE`` findings are built here too, under a rule id of their own. They
are not failures - they are the coverage record, and a report without them cannot
tell a reader whether "no findings" means honest documentation or an engine that
answered nothing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason
from veritas.core.models.claims import Claim, ClaimKind
from veritas.core.models.findings import Evidence, Finding, Severity, Verdict
from veritas.shared.errors import DomainValidationError

__all__ = ["BROKEN_SEVERITY", "UNVERIFIABLE_RULE_ID", "FindingBuilder", "severity_for"]

#: The reserved rule id every abstention is reported under. Numbered zero
#: because it answers nothing: it records that no rule could.
UNVERIFIABLE_RULE_ID: Final = "V000-unverifiable"

#: How much a contradiction matters, by what was contradicted. High is reserved
#: for claims a reader would act on directly - copying an example, calling a
#: parameter by name - because those cost time before the mistake is visible.
#: Medium is a value that misleads without failing.
BROKEN_SEVERITY: Final[Mapping[ClaimKind, Severity]] = MappingProxyType(
    {
        ClaimKind.SYMBOL_EXISTS: Severity.HIGH,
        ClaimKind.SIGNATURE: Severity.HIGH,
        ClaimKind.PARAMETER_EXISTS: Severity.HIGH,
        ClaimKind.USAGE_EXAMPLE: Severity.HIGH,
        ClaimKind.ROUTE: Severity.HIGH,
        ClaimKind.CLI_FLAG: Severity.HIGH,
        ClaimKind.DEFAULT_VALUE: Severity.MEDIUM,
        ClaimKind.RETURN_TYPE: Severity.MEDIUM,
        ClaimKind.CONSTANT_VALUE: Severity.MEDIUM,
        # Unreachable: ``Finding`` rejects a broken verdict on a prose claim.
        # Present so the table is total and stays total as kinds are added.
        ClaimKind.PROSE: Severity.MEDIUM,
    }
)


def severity_for(verdict: Verdict, kind: ClaimKind) -> Severity:
    """Return how much a finding of this verdict about this kind matters.

    Everything that is not a contradiction is ``LOW``: an agreement asks a
    reader to do nothing, and an abstention asks them to know something.
    """
    if verdict is Verdict.VERIFIED_BROKEN:
        return BROKEN_SEVERITY[kind]
    return Severity.LOW


@dataclass(frozen=True, slots=True)
class FindingBuilder:
    """Assembles findings from outcomes. Stateless, and the only route to one."""

    def build(self, claim: Claim, outcome: Outcome, *, rule_id: str) -> Finding:
        """Return the finding ``outcome`` describes.

        Raises:
            DomainValidationError: If the outcome is an abstention. Abstentions
                belong to the engine, which reports one per claim rather than
                one per rule that declined.
        """
        verdict = outcome.verdict
        if verdict is None:
            raise DomainValidationError(
                "An abstention is not a finding a rule may report",
                rule_id=rule_id,
                reason=outcome.reason.code.value,
            )
        return Finding(
            claim=claim,
            verdict=verdict,
            severity=severity_for(verdict, claim.kind),
            rule_id=rule_id,
            message=outcome.reason.message,
            evidence=outcome.evidence,
            changes=outcome.changes,
        )

    def unverifiable(
        self, claim: Claim, reason: Reason, *, evidence: tuple[Evidence, ...] = ()
    ) -> Finding:
        """Return the finding that records why no rule could answer ``claim``.

        Raises:
            DomainValidationError: If ``reason`` is one that reaches a verdict.
        """
        if reason.verdict is not None:
            raise DomainValidationError(
                "An unverifiable finding must carry a reason that concludes nothing",
                reason=reason.code.value,
                declares=reason.verdict.value,
            )
        return Finding(
            claim=claim,
            verdict=Verdict.UNVERIFIABLE,
            severity=severity_for(Verdict.UNVERIFIABLE, claim.kind),
            rule_id=UNVERIFIABLE_RULE_ID,
            message=reason.message,
            evidence=evidence,
        )
