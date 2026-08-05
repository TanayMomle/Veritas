"""Claims in, findings out - the whole of stage five in one object.

The engine owns composition and one decision, and nothing else. All the
judgement lives in the rules, which is what keeps the interesting parts testable
against a single claim.

The decision is what to do when no rule reaches a verdict. A claim that every
applicable rule declined is not silence: it is a coverage gap, and a report that
omits it cannot tell a reader whether "no findings" means the documentation is
honest or the engine answered nothing. So the engine emits one ``UNVERIFIABLE``
finding carrying the first abstention in registration order - **one**, because a
claim that three rules declined for three reasons is still one gap, and three
comments on one line is how a checker teaches reviewers to skim.

Two consequences follow, and both are deliberate:

* a claim that reached a verdict never also produces an abstention, so a break
  and a shrug can never appear on the same line;
* a claim no rule supports at all still produces a finding, under
  :data:`~veritas.analysis.verification.findings.UNVERIFIABLE_RULE_ID`, naming
  the kind nothing answered.

The verification context is built once per run rather than once per claim: it
indexes the routes and the owned roots, and no rule should pay for another
rule's lookups.

Findings are ordered by location, then by the claim's own identity, then by rule
id - a total key, so the output cannot depend on the order the claims arrived in,
and pinned by a golden snapshot. Presentation order is a different question, and
it belongs to :meth:`~veritas.core.models.analysis.AnalysisReport.build`.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.findings import FindingBuilder
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.registry import RuleRegistry
from veritas.core.models.analysis import AnalysisContext
from veritas.core.models.claims import Claim, ClaimKind
from veritas.core.models.findings import Finding, Verdict

__all__ = ["VerificationEngine", "VerificationResult"]

_BUILDER: Final = FindingBuilder()


@dataclass(frozen=True, slots=True)
class VerificationResult:
    """Every finding one verification pass produced.

    Carries its own counters rather than an
    :class:`~veritas.core.models.analysis.AnalysisStats`: that type counts what
    was *scanned*, and verification's denominator is claims, not files. Folding
    a verdict count into it would be a change to a frozen model for the benefit
    of one caller that does not exist yet.
    """

    findings: tuple[Finding, ...] = ()
    _by_verdict: Mapping[Verdict, int] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        counts = dict.fromkeys(Verdict, 0)
        for finding in self.findings:
            counts[finding.verdict] += 1
        object.__setattr__(self, "_by_verdict", MappingProxyType(counts))

    @classmethod
    def build(cls, findings: Sequence[Finding] = ()) -> VerificationResult:
        """Return a result whose order depends on the claims, never on the rules."""
        return cls(findings=tuple(sorted(findings, key=_ordering)))

    @property
    def verdict_counts(self) -> Mapping[Verdict, int]:
        """Number of findings per verdict, zeroes included."""
        return self._by_verdict

    @property
    def broken(self) -> tuple[Finding, ...]:
        """Findings the symbol table proved false."""
        return self._with(Verdict.VERIFIED_BROKEN)

    @property
    def consistent(self) -> tuple[Finding, ...]:
        """Findings that were checked and still hold."""
        return self._with(Verdict.VERIFIED_CONSISTENT)

    @property
    def unverifiable(self) -> tuple[Finding, ...]:
        """Claims no rule could answer - the coverage record for this run."""
        return self._with(Verdict.UNVERIFIABLE)

    def _with(self, verdict: Verdict) -> tuple[Finding, ...]:
        return tuple(finding for finding in self.findings if finding.verdict is verdict)

    def __iter__(self) -> Iterator[Finding]:
        return iter(self.findings)

    def __len__(self) -> int:
        return len(self.findings)


@dataclass(frozen=True, slots=True)
class VerificationEngine:
    """Runs a registry of rules over every claim in an analysis context."""

    registry: RuleRegistry

    def verify(self, context: AnalysisContext) -> VerificationResult:
        """Return a finding for every claim the context carries."""
        verification = VerificationContext.of(context)
        return VerificationResult.build(
            [
                finding
                for claim in context.claims
                for finding in self.verify_claim(claim, verification)
            ]
        )

    def verify_claim(self, claim: Claim, context: VerificationContext) -> tuple[Finding, ...]:
        """Return what every applicable rule concluded about one claim.

        Never empty: a claim nothing could answer yields the abstention that
        says so.
        """
        decided: list[Finding] = []
        abstentions: list[Outcome] = []
        for rule in self.registry.rules_for(claim):
            outcome = rule.evaluate(claim, context)
            if outcome.is_decided:
                decided.append(_BUILDER.build(claim, outcome, rule_id=rule.rule_id))
            else:
                abstentions.append(outcome)
        if decided:
            return tuple(decided)
        if abstentions:
            first = abstentions[0]
            return (_BUILDER.unverifiable(claim, first.reason, evidence=first.evidence),)
        return (_BUILDER.unverifiable(claim, _unanswered(claim)),)


def _unanswered(claim: Claim) -> Reason:
    """Return why no rule was even applicable to ``claim``."""
    code = (
        ReasonCode.NOT_DETERMINISTIC
        if claim.kind is ClaimKind.PROSE
        else ReasonCode.NO_RULE
    )
    return Reason.of(code, kind=claim.kind.value)


def _ordering(finding: Finding) -> tuple[tuple[str, int, int], tuple[str, str, str, str], str]:
    """Sort key: where the claim is, which claim it is, then which rule spoke.

    The claim's own identity is the middle term rather than just its kind. A
    documentation line can carry several claims of one kind - two constants named
    in one sentence, two parameters in one row - and a key that cannot separate
    them falls back on the order the claims arrived in, which is not an order the
    engine controls.
    """
    return (finding.claim.location.sort_key, finding.claim.identity, finding.rule_id)
