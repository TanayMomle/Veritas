"""Domain models: the vocabulary every Veritas layer shares.

These types are pure data with enforced invariants. They perform no I/O, import
nothing outside ``veritas.shared``, and are immutable, which is what allows a
verification rule to be a pure function and a test to construct a symbol table
by hand instead of by parsing a repository.

See ``docs/architecture/domain-model.md`` for the narrative version.
"""

from veritas.core.models.analysis import (
    REPORT_SCHEMA_VERSION,
    AnalysisContext,
    AnalysisReport,
    AnalysisStats,
    AnalysisTarget,
)
from veritas.core.models.changes import ChangeKind, ChangeSet, SemanticChange
from veritas.core.models.claims import Claim, ClaimKind, ClaimSet
from veritas.core.models.documents import Document, DocumentKind
from veritas.core.models.findings import (
    RULE_ID_PATTERN,
    Evidence,
    Finding,
    Severity,
    SuggestedFix,
    Verdict,
)
from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import (
    Parameter,
    ParameterKind,
    Signature,
    Symbol,
    SymbolKind,
    SymbolTable,
)

__all__ = [
    "REPORT_SCHEMA_VERSION",
    "RULE_ID_PATTERN",
    "AnalysisContext",
    "AnalysisReport",
    "AnalysisStats",
    "AnalysisTarget",
    "ChangeKind",
    "ChangeSet",
    "Claim",
    "ClaimKind",
    "ClaimSet",
    "Document",
    "DocumentKind",
    "Evidence",
    "Finding",
    "Parameter",
    "ParameterKind",
    "SemanticChange",
    "Severity",
    "Signature",
    "SourceLocation",
    "SuggestedFix",
    "Symbol",
    "SymbolKind",
    "SymbolTable",
    "Verdict",
]
