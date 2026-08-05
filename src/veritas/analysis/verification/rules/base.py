"""The shape every verification rule has.

:class:`~veritas.core.ports.verification.ClaimVerifier` is the frozen port: a
rule id, the claim kinds it answers, and ``verify(claim, context)`` returning a
finding or ``None``. This adds the two things a *deterministic* rule also needs
and implements the port once, for all of them.

``verify`` is :func:`~typing.final` and does three things a rule must never do
for itself: it wraps the analysis context, it turns an
:class:`~veritas.analysis.verification.outcomes.Outcome` into a finding through
:class:`~veritas.analysis.verification.findings.FindingBuilder`, and it returns
``None`` for an abstention. A rule that could build its own finding could pick
its own severity, write its own message and skip the evidence requirement; none
of those are decisions a rule gets to make.

The subclass implements :meth:`evaluate` and nothing else of consequence. It
receives a :class:`~veritas.analysis.verification.context.VerificationContext`
that the engine built once, so a rule never pays for another rule's indexes.

``supported_changes`` is documentation with teeth: it declares which
:class:`~veritas.core.models.changes.ChangeKind` a rule is able to cite when it
explains a contradiction. It is empty for a rule that reasons from head state
alone, and the registry rejects a rule that declares none of the kinds it uses
by inspection in review rather than at runtime - the value's real job is to make
"what can this rule explain?" answerable without reading the body.
"""

from __future__ import annotations

from abc import abstractmethod
from typing import Final, final

from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.findings import FindingBuilder
from veritas.analysis.verification.outcomes import Outcome
from veritas.core.models.analysis import AnalysisContext
from veritas.core.models.changes import ChangeKind
from veritas.core.models.claims import Claim
from veritas.core.models.findings import Finding
from veritas.core.ports.verification import ClaimVerifier

__all__ = ["VerificationRule"]

_BUILDER: Final = FindingBuilder()


class VerificationRule(ClaimVerifier):
    """A deterministic answer to one family of claims."""

    @property
    @abstractmethod
    def description(self) -> str:
        """One line describing what this rule can prove.

        Shown when rules are listed, and the first thing read when a finding is
        disputed, so it states the rule's limit rather than its ambition.
        """

    @property
    def supported_changes(self) -> frozenset[ChangeKind]:
        """Semantic changes this rule can cite when explaining a contradiction.

        Empty by default: a rule that compares documentation to the head symbol
        table needs no diff, and works identically on a full scan.
        """
        return frozenset()

    @abstractmethod
    def evaluate(self, claim: Claim, context: VerificationContext) -> Outcome:
        """Return what this rule concludes about ``claim``.

        Must be a pure function of its arguments: no filesystem, no network, no
        model inference, no global state, and no reading of
        :attr:`~veritas.core.models.claims.Claim.confidence` - how confidently a
        claim was *read* is an extractor's opinion, and a verdict that consults
        one is no longer deterministic.
        """

    @final
    def verify(self, claim: Claim, context: AnalysisContext) -> Finding | None:
        """Return a finding for ``claim``, or ``None`` if this rule abstains.

        The port-compatible entry point, and the one a caller with a bare
        :class:`~veritas.core.models.analysis.AnalysisContext` uses. The engine
        calls :meth:`evaluate` instead, because it has already built the
        verification context once for the whole run.
        """
        outcome = self.evaluate(claim, VerificationContext.of(context))
        if not outcome.is_decided:
            return None
        return _BUILDER.build(claim, outcome, rule_id=self.rule_id)
