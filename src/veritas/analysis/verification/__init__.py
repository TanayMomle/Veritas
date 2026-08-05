"""Verification: claims meet the symbol table, and a verdict is defended.

The fifth stage of ``docs/architecture/overview.md``::

    AnalysisContext -> VerificationEngine -> VerificationResult

Every finding this layer produces carries four things, and none of them is
optional: the claim that was examined, the evidence that answers it, the reason
derived from that evidence, and the verdict. Three verdicts are reachable -
``VERIFIED_BROKEN``, ``VERIFIED_CONSISTENT`` and ``UNVERIFIABLE`` - and the third
is not a failure. It is the record of everything the engine declined to answer,
without which "no findings" cannot be told apart from "nothing was checked".

The state of the code decides a verdict; a recorded
:class:`~veritas.core.models.changes.SemanticChange` explains it. That split is
what lets the engine work identically on a pull request and on a full scan of one
revision, where there is no diff to consult and
:attr:`~veritas.core.models.findings.Finding.changes` is legitimately empty.

Nothing here compares documentation text, calls a model, or consults how
confidently a claim was read. A rule is a pure function of ``(claim, context)``,
and where that is not enough to answer, it abstains and says why
(``docs/adr/0006-verification-evidence-and-abstention.md``).
"""

from veritas.analysis.verification.context import SymbolResolution, VerificationContext
from veritas.analysis.verification.engine import VerificationEngine, VerificationResult
from veritas.analysis.verification.findings import (
    UNVERIFIABLE_RULE_ID,
    FindingBuilder,
    severity_for,
)
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import (
    REASON_TEMPLATES,
    REASON_VERDICTS,
    Reason,
    ReasonCode,
)
from veritas.analysis.verification.registry import RuleRegistry
from veritas.analysis.verification.rules import DEFAULT_RULES, VerificationRule
from veritas.analysis.verification.signatures import CallableView, callable_view

__all__ = [
    "DEFAULT_RULES",
    "REASON_TEMPLATES",
    "REASON_VERDICTS",
    "UNVERIFIABLE_RULE_ID",
    "CallableView",
    "FindingBuilder",
    "Outcome",
    "Reason",
    "ReasonCode",
    "RuleRegistry",
    "SymbolResolution",
    "VerificationContext",
    "VerificationEngine",
    "VerificationResult",
    "VerificationRule",
    "callable_view",
    "severity_for",
]
