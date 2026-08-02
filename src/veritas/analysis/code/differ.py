"""Comparing two symbol tables into a typed :class:`~veritas.core.models.ChangeSet`.

A line diff says ``src/client.py`` changed. That is not something a rule can
reason about. This stage says ``PARAMETER_RENAMED: Client.fetch.timeout
(timeout -> timeout_s)``, which is - and which a finding can cite verbatim.

The comparison is deterministic and total: every symbol present at either
revision is accounted for exactly once, and the result is ordered by
:meth:`~veritas.core.models.ChangeSet.build` rather than by dictionary
iteration.

Two limits are deliberate, and both follow from
``docs/adr/0001-deterministic-verification.md``:

* **A rename is recognised only when the evidence is unambiguous** - same
  enclosing scope, same kind, identical body, and exactly one candidate on each
  side. Everything else is reported as a removal plus an addition. That is
  weaker information, but it is never the wrong information.
* **What cannot be classified is not invented.** Classes carry no body hash, so
  a renamed class is a removal and an addition; a function becoming ``async``
  has no :class:`~veritas.core.models.ChangeKind` and so produces none. A gap in
  the vocabulary shows up as a missing finding, never as a wrong one.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass

from veritas.analysis.code.signature_diff import diff_signatures
from veritas.core.models.changes import ChangeKind, ChangeSet, SemanticChange
from veritas.core.models.symbols import Symbol, SymbolKind, SymbolTable

__all__ = ["SemanticDiffer"]

#: What a rename is matched on. A symbol with no body hash - a class, a module,
#: a constant, a route - can never be paired, because nothing about it is
#: distinctive enough to rule out a coincidence.
_RenameKey = tuple[str | None, SymbolKind, str]


@dataclass(frozen=True, slots=True)
class SemanticDiffer:
    """Turns two revisions of a symbol table into classified changes."""

    def diff(self, base: SymbolTable, head: SymbolTable) -> ChangeSet:
        """Return every change from ``base`` to ``head``."""
        before = {symbol.qualified_name: symbol for symbol in base}
        after = {symbol.qualified_name: symbol for symbol in head}

        renames = _pair_renames(before, after)
        changes: list[SemanticChange] = []

        for old_name, new_name in sorted(renames.items()):
            old, new = before[old_name], after[new_name]
            changes.append(
                SemanticChange(
                    kind=ChangeKind.SYMBOL_RENAMED,
                    qualified_name=new_name,
                    location=new.location,
                    before=old_name,
                    after=new_name,
                    previous_qualified_name=old_name,
                )
            )
            changes.extend(_compare(old, new, previous_qualified_name=old_name))

        renamed_to = set(renames.values())
        for name in sorted(before.keys() - after.keys() - renames.keys()):
            changes.append(
                SemanticChange(
                    kind=ChangeKind.SYMBOL_REMOVED,
                    qualified_name=name,
                    location=before[name].location,
                    before=before[name].render(),
                )
            )
        for name in sorted(after.keys() - before.keys() - renamed_to):
            changes.append(
                SemanticChange(
                    kind=ChangeKind.SYMBOL_ADDED,
                    qualified_name=name,
                    location=after[name].location,
                    after=after[name].render(),
                )
            )
        for name in sorted(before.keys() & after.keys()):
            changes.extend(_compare(before[name], after[name]))

        return ChangeSet.build(changes, base_revision=base.revision, head_revision=head.revision)


def _compare(
    before: Symbol, after: Symbol, *, previous_qualified_name: str | None = None
) -> Iterator[SemanticChange]:
    """Yield the differences between two versions of one symbol."""

    def change(
        kind: ChangeKind, *, before_text: str | None = None, after_text: str | None = None
    ) -> SemanticChange:
        return SemanticChange(
            kind=kind,
            qualified_name=after.qualified_name,
            location=after.location,
            before=before_text,
            after=after_text,
            previous_qualified_name=previous_qualified_name,
        )

    if before.kind is not after.kind:
        # A function that became a constant has no signature to compare and no
        # value to compare it against; the kind change is the whole story.
        yield change(
            ChangeKind.SYMBOL_KIND_CHANGED,
            before_text=before.kind.value,
            after_text=after.kind.value,
        )
        return

    if before.signature is not None and after.signature is not None:
        yield from diff_signatures(
            before.signature,
            after.signature,
            qualified_name=after.qualified_name,
            location=after.location,
            previous_qualified_name=previous_qualified_name,
        )

    if after.kind is SymbolKind.CONSTANT and before.value != after.value:
        yield change(
            ChangeKind.CONSTANT_VALUE_CHANGED, before_text=before.value, after_text=after.value
        )

    if before.docstring != after.docstring:
        # No before/after text: both revisions are in the caller's hands as
        # symbol tables, and copying a docstring into every change would bloat
        # the set for a fact whose value is the kind alone.
        yield change(ChangeKind.DOCSTRING_CHANGED)

    # Both hashes have to exist: a symbol that gained or lost one changed kind,
    # not behaviour, and that is a different fact entirely.
    comparable = before.body_hash is not None and after.body_hash is not None
    if comparable and before.body_hash != after.body_hash:
        yield change(
            ChangeKind.BODY_CHANGED, before_text=before.body_hash, after_text=after.body_hash
        )


def _pair_renames(before: Mapping[str, Symbol], after: Mapping[str, Symbol]) -> dict[str, str]:
    """Return ``{old name: new name}`` for renames that are beyond doubt."""
    departures = _index(before[name] for name in before.keys() - after.keys())
    arrivals = _index(after[name] for name in after.keys() - before.keys())
    return {
        departures[key][0]: arrivals[key][0]
        for key in sorted(departures.keys() & arrivals.keys())
        if len(departures[key]) == 1 and len(arrivals[key]) == 1
    }


def _index(symbols: Iterable[Symbol]) -> dict[_RenameKey, list[str]]:
    """Group qualified names by what makes a rename recognisable."""
    grouped: dict[_RenameKey, list[str]] = {}
    for symbol in symbols:
        if symbol.body_hash is None:
            continue
        grouped.setdefault((symbol.parent, symbol.kind, symbol.body_hash), []).append(
            symbol.qualified_name
        )
    return {key: sorted(names) for key, names in grouped.items()}
