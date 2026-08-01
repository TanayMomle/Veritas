"""Analysis inputs and outputs.

:class:`AnalysisContext` is everything a verification rule is allowed to look
at. Passing it explicitly - rather than letting rules reach for a repository, a
network client or global state - is what makes a rule a pure function of
``(claim, context)``, and therefore what makes the golden-corpus test suite
possible.

:class:`AnalysisReport` is the single result type. The CLI renders it, the API
serialises it, the GitHub adapter publishes it; none of them re-derive anything.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from types import MappingProxyType
from typing import Final

from veritas.core.models.changes import ChangeSet, SemanticChange
from veritas.core.models.claims import ClaimSet
from veritas.core.models.findings import Finding, Severity, Verdict
from veritas.core.models.symbols import SymbolTable
from veritas.shared.errors import DomainValidationError

__all__ = [
    "REPORT_SCHEMA_VERSION",
    "AnalysisContext",
    "AnalysisReport",
    "AnalysisStats",
    "AnalysisTarget",
]

#: Bumped whenever the persisted or published shape of a report changes in a way
#: a consumer must notice. Stored alongside every report.
REPORT_SCHEMA_VERSION: Final = 1


@dataclass(frozen=True, slots=True)
class AnalysisTarget:
    """What was analysed.

    Attributes:
        repository: Identifier of the source, such as ``owner/name`` for GitHub
            or a filesystem label for a local run.
        head_revision: The revision whose documentation was checked.
        base_revision: The revision compared against. ``None`` for a full scan
            of a single revision, where every claim is checked from scratch
            rather than only those touched by a diff.
    """

    repository: str
    head_revision: str | None = None
    base_revision: str | None = None

    def __post_init__(self) -> None:
        if not self.repository.strip():
            raise DomainValidationError("Analysis target must name a repository")

    @property
    def is_incremental(self) -> bool:
        """Whether this run compared two revisions rather than scanning one."""
        return self.base_revision is not None

    def __str__(self) -> str:
        if self.base_revision and self.head_revision:
            return f"{self.repository}@{self.base_revision}..{self.head_revision}"
        if self.head_revision:
            return f"{self.repository}@{self.head_revision}"
        return self.repository


@dataclass(frozen=True, slots=True)
class AnalysisStats:
    """Coverage counters for one run.

    Reported alongside findings because "zero findings" means nothing without
    them: it could mean the documentation is honest, or that nothing was parsed.
    ``parse_failures`` in particular must be visible, never swallowed.
    """

    files_scanned: int = 0
    files_skipped: int = 0
    parse_failures: int = 0
    symbols_indexed: int = 0
    documents_scanned: int = 0
    claims_extracted: int = 0

    def __post_init__(self) -> None:
        negative = {
            name: value
            for name, value in (
                ("files_scanned", self.files_scanned),
                ("files_skipped", self.files_skipped),
                ("parse_failures", self.parse_failures),
                ("symbols_indexed", self.symbols_indexed),
                ("documents_scanned", self.documents_scanned),
                ("claims_extracted", self.claims_extracted),
            )
            if value < 0
        }
        if negative:
            raise DomainValidationError("Counters must not be negative", **negative)


@dataclass(frozen=True, slots=True)
class AnalysisContext:
    """Everything a verification rule may consult.

    Attributes:
        symbols: The symbol table at the head revision - the oracle.
        claims: Claims extracted from the documentation at head.
        changes: Semantic changes from base to head. Empty for a full scan.
        base_symbols: The symbol table at base, when a comparison was made.
            Rules use it to explain *how* a claim became false, not whether it is.
    """

    symbols: SymbolTable
    claims: ClaimSet = field(default_factory=ClaimSet)
    changes: ChangeSet = field(default_factory=ChangeSet)
    base_symbols: SymbolTable | None = None

    @property
    def is_incremental(self) -> bool:
        """Whether a base revision was available for comparison."""
        return self.base_symbols is not None

    def changes_for(self, qualified_name: str) -> tuple[SemanticChange, ...]:
        """Return the semantic changes affecting ``qualified_name``."""
        return self.changes.for_symbol(qualified_name)


@dataclass(frozen=True, slots=True)
class AnalysisReport:
    """The result of one analysis run."""

    target: AnalysisTarget
    started_at: datetime
    finished_at: datetime
    findings: tuple[Finding, ...] = ()
    stats: AnalysisStats = field(default_factory=AnalysisStats)
    schema_version: int = REPORT_SCHEMA_VERSION
    _by_verdict: Mapping[Verdict, int] = field(init=False, repr=False, compare=False)
    _by_severity: Mapping[Severity, int] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        for name, moment in (("started_at", self.started_at), ("finished_at", self.finished_at)):
            if moment.tzinfo is None:
                raise DomainValidationError("Timestamps must be timezone-aware", field_name=name)
        if self.finished_at < self.started_at:
            raise DomainValidationError("Report finished before it started")

        verdicts = dict.fromkeys(Verdict, 0)
        severities = dict.fromkeys(Severity, 0)
        for finding in self.findings:
            verdicts[finding.verdict] += 1
            severities[finding.severity] += 1
        object.__setattr__(self, "_by_verdict", MappingProxyType(verdicts))
        object.__setattr__(self, "_by_severity", MappingProxyType(severities))

    @classmethod
    def build(
        cls,
        target: AnalysisTarget,
        started_at: datetime,
        finished_at: datetime,
        findings: Sequence[Finding] = (),
        stats: AnalysisStats | None = None,
    ) -> AnalysisReport:
        """Return a report with findings in presentation order.

        Deduplicates by fingerprint, so a rule firing twice on the same claim
        cannot produce two comments on the same line.
        """
        unique: dict[str, Finding] = {}
        for finding in findings:
            unique.setdefault(finding.fingerprint, finding)
        return cls(
            target=target,
            started_at=started_at,
            finished_at=finished_at,
            findings=tuple(sorted(unique.values(), key=lambda item: item.sort_key)),
            stats=stats if stats is not None else AnalysisStats(),
        )

    @property
    def duration_seconds(self) -> float:
        """Wall-clock duration of the run."""
        return (self.finished_at - self.started_at).total_seconds()

    @property
    def broken(self) -> tuple[Finding, ...]:
        """Findings proven false by the symbol table."""
        return tuple(
            finding for finding in self.findings if finding.verdict is Verdict.VERIFIED_BROKEN
        )

    @property
    def actionable(self) -> tuple[Finding, ...]:
        """Findings that ask a human to change something."""
        return tuple(finding for finding in self.findings if finding.is_actionable)

    @property
    def verdict_counts(self) -> Mapping[Verdict, int]:
        """Number of findings per verdict, including zeroes."""
        return self._by_verdict

    @property
    def severity_counts(self) -> Mapping[Severity, int]:
        """Number of findings per severity, including zeroes."""
        return self._by_severity

    def with_findings(self, findings: Sequence[Finding]) -> AnalysisReport:
        """Return a copy carrying ``findings``, preserving everything else.

        Used by the remediation stage, which attaches suggested fixes without
        being permitted to alter verdicts.
        """
        return AnalysisReport.build(
            target=self.target,
            started_at=self.started_at,
            finished_at=self.finished_at,
            findings=findings,
            stats=self.stats,
        )

    def __iter__(self) -> Iterator[Finding]:
        return iter(self.findings)

    def __len__(self) -> int:
        return len(self.findings)
