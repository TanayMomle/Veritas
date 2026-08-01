"""Port: deciding whether a claim is still true.

A rule is a pure function of ``(claim, context)``. It may consult only the
:class:`~veritas.core.models.analysis.AnalysisContext` it is handed - no
filesystem, no network, no model inference, no global state. That restriction is
what makes verdicts reproducible, what makes the golden-corpus suite a genuine
regression net, and what lets a finding be defended line by line in review.

A rule returns ``None`` when it has nothing to say. Silence is the default:
Veritas reports a break only when it can cite the code that proves one.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from veritas.core.models.analysis import AnalysisContext
from veritas.core.models.claims import Claim, ClaimKind
from veritas.core.models.findings import Finding

__all__ = ["ClaimVerifier"]


class ClaimVerifier(ABC):
    """Answers one family of claims against the symbol table."""

    @property
    @abstractmethod
    def rule_id(self) -> str:
        """Identifier of the form ``V<number>-<slug>``.

        Must match :data:`~veritas.core.models.findings.RULE_ID_PATTERN`. Every
        finding this rule emits carries it, so users can reference and suppress
        the rule by a stable name.
        """

    @property
    @abstractmethod
    def supported_kinds(self) -> frozenset[ClaimKind]:
        """Claim kinds this rule can answer."""

    @abstractmethod
    def verify(self, claim: Claim, context: AnalysisContext) -> Finding | None:
        """Return a finding for ``claim``, or ``None`` if the rule abstains.

        Implementations must abstain rather than guess. In particular, when
        :meth:`~veritas.core.models.symbols.SymbolTable.resolve` returns more
        than one candidate, the reference is ambiguous and no verdict may be
        reported: a confident finding derived from the wrong symbol is worse
        than no finding at all.
        """

    def supports(self, claim: Claim) -> bool:
        """Return whether this rule can answer ``claim``."""
        return claim.kind in self.supported_kinds
