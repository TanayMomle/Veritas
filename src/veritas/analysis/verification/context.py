"""Everything a verification rule may consult, and the three questions it asks.

:class:`~veritas.core.models.analysis.AnalysisContext` is the frozen contract:
head symbols, claims, changes, and base symbols when a comparison was made. This
wraps it with the lookups every rule needs, so that "which symbol is this?" has
exactly one answer in the engine rather than one per rule.

Resolution is *not* reimplemented. It delegates to
:meth:`~veritas.core.models.SymbolTable.resolve` and reports its three outcomes
using :class:`~veritas.analysis.docs.linker.LinkStatus`, the vocabulary the
linking stage already established. Two implementations of "which symbol is this"
is two answers, and the second one is wrong on the day they drift.

**Ownership** is the third question, and it is the answer to the false positive
phase 2 handed downstream (``docs/progress.md``, debt item 8). A README that
writes ``requests.get(url)`` or a doctest that uses a fixture nobody constructs
produces claims naming symbols this repository never owned. Reading "absent from
the symbol table" as "documented symbol deleted" fires on every one of them.

A repository owns a root when it declares a module under it. The distinction is
never used to *decide* anything - both an owned and an unowned dead reference
abstain - but it is what lets the abstention say which of the two happened, so a
coverage gap in our own namespace is visible instead of buried among other
people's packages.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from veritas.analysis.docs.linker import LinkStatus
from veritas.core.models.analysis import AnalysisContext
from veritas.core.models.changes import ChangeSet, SemanticChange
from veritas.core.models.claims import ClaimSet
from veritas.core.models.symbols import Symbol, SymbolKind, SymbolTable

__all__ = ["SymbolResolution", "VerificationContext"]


@dataclass(frozen=True, slots=True)
class SymbolResolution:
    """What one reference resolved to, and how certainly.

    Attributes:
        reference: The subject as the documentation wrote it.
        status: Resolved, ambiguous, or matching nothing.
        candidates: Every matching symbol, in table order. More than one is an
            ambiguity a rule must abstain on, never choose between.
    """

    reference: str
    status: LinkStatus
    candidates: tuple[Symbol, ...] = ()

    @property
    def symbol(self) -> Symbol | None:
        """The single matching symbol, or ``None`` when there is not exactly one."""
        return self.candidates[0] if self.status is LinkStatus.RESOLVED else None

    @property
    def names(self) -> tuple[str, ...]:
        """Qualified names of every candidate, for evidence and diagnostics."""
        return tuple(candidate.qualified_name for candidate in self.candidates)


@dataclass(frozen=True, slots=True)
class VerificationContext:
    """The read-only world a rule is evaluated against.

    Built once per run by the engine, not once per claim: deriving the owned
    roots costs a pass over the symbol table, and a rule must never pay for
    another rule's lookups.
    """

    analysis: AnalysisContext
    _roots: frozenset[str] = field(init=False, repr=False, compare=False)
    _routes: Mapping[str, tuple[Symbol, ...]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        tables = [self.analysis.symbols]
        if self.analysis.base_symbols is not None:
            tables.append(self.analysis.base_symbols)
        object.__setattr__(
            self,
            "_roots",
            frozenset(
                symbol.qualified_name.partition(".")[0]
                for table in tables
                for symbol in table.by_kind(SymbolKind.MODULE)
            ),
        )

        # A route is indexed as ``handler[METHOD /path]``, and documentation
        # names the handler. Grouping once turns "which routes does this handler
        # declare?" into a lookup instead of a scan per claim.
        grouped: dict[str, list[Symbol]] = {}
        for symbol in self.analysis.symbols.by_kind(SymbolKind.ROUTE):
            grouped.setdefault(symbol.qualified_name.partition("[")[0], []).append(symbol)
        object.__setattr__(
            self,
            "_routes",
            MappingProxyType({key: tuple(value) for key, value in grouped.items()}),
        )

    @classmethod
    def of(cls, analysis: AnalysisContext) -> VerificationContext:
        """Return the verification view of ``analysis``."""
        return cls(analysis=analysis)

    @property
    def symbols(self) -> SymbolTable:
        """The symbol table at head - the oracle every verdict is measured against."""
        return self.analysis.symbols

    @property
    def base_symbols(self) -> SymbolTable | None:
        """The symbol table at base, when a comparison was made."""
        return self.analysis.base_symbols

    @property
    def claims(self) -> ClaimSet:
        """The claims extracted from the documentation at head."""
        return self.analysis.claims

    @property
    def changes(self) -> ChangeSet:
        """The semantic changes from base to head. Empty on a full scan."""
        return self.analysis.changes

    @property
    def is_incremental(self) -> bool:
        """Whether a base revision was available to compare against."""
        return self.analysis.is_incremental

    @property
    def owned_roots(self) -> frozenset[str]:
        """Top-level names under which this repository declares a module."""
        return self._roots

    def resolve(self, reference: str) -> SymbolResolution:
        """Resolve ``reference`` against the head symbol table."""
        return _resolution(self.symbols, reference)

    def resolve_at_base(self, reference: str) -> SymbolResolution:
        """Resolve ``reference`` against the base symbol table.

        Returns an unknown resolution when there is no base revision, so a full
        scan takes the same code path as an incremental run that found nothing.
        """
        if self.base_symbols is None:
            return SymbolResolution(reference=reference, status=LinkStatus.UNKNOWN)
        return _resolution(self.base_symbols, reference)

    def changes_for(self, qualified_name: str) -> tuple[SemanticChange, ...]:
        """Return the changes affecting ``qualified_name``, renames of it included."""
        return self.changes.for_symbol(qualified_name)

    def routes_for(self, qualified_name: str) -> tuple[Symbol, ...]:
        """Return the routes the handler ``qualified_name`` declares, in table order."""
        return self._routes.get(qualified_name, ())

    def owns(self, reference: str) -> bool:
        """Whether ``reference`` is rooted in a package this repository declares."""
        return reference.partition(".")[0] in self._roots


def _resolution(table: SymbolTable, reference: str) -> SymbolResolution:
    """Return the outcome of resolving ``reference`` against one table."""
    candidates = table.resolve(reference)
    if not candidates:
        status = LinkStatus.UNKNOWN
    elif len(candidates) == 1:
        status = LinkStatus.RESOLVED
    else:
        status = LinkStatus.AMBIGUOUS
    return SymbolResolution(reference=reference, status=status, candidates=candidates)
