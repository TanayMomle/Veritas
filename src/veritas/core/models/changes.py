"""Semantic change between two revisions.

This is deliberately *not* a textual diff. A line diff tells you that
``src/client.py`` changed; it cannot tell you that the ``timeout`` parameter was
renamed, which is the only fact that determines whether a documented call is now
false. Verification rules match on :class:`ChangeKind`, so the set below is the
vocabulary of everything Veritas can reason about - and an unrepresented change
is a gap that shows up as a missing finding, not as a wrong one.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

from veritas.core.models.location import SourceLocation
from veritas.shared.errors import DomainValidationError

__all__ = ["ChangeKind", "ChangeSet", "SemanticChange"]


class ChangeKind(StrEnum):
    """A single classified difference between two symbol tables."""

    SYMBOL_ADDED = "symbol_added"
    SYMBOL_REMOVED = "symbol_removed"
    SYMBOL_RENAMED = "symbol_renamed"
    SYMBOL_KIND_CHANGED = "symbol_kind_changed"

    PARAMETER_ADDED = "parameter_added"
    PARAMETER_REMOVED = "parameter_removed"
    PARAMETER_RENAMED = "parameter_renamed"
    PARAMETER_REORDERED = "parameter_reordered"
    PARAMETER_KIND_CHANGED = "parameter_kind_changed"
    DEFAULT_CHANGED = "default_changed"
    ANNOTATION_CHANGED = "annotation_changed"
    RETURN_TYPE_CHANGED = "return_type_changed"

    CONSTANT_VALUE_CHANGED = "constant_value_changed"

    #: The implementation changed while the interface did not. Cannot break a
    #: signature claim, but it is the trigger for re-examining prose that
    #: describes behaviour.
    BODY_CHANGED = "body_changed"

    #: The author already edited the attached documentation. Used to suppress
    #: findings the pull request has evidently addressed.
    DOCSTRING_CHANGED = "docstring_changed"


#: Changes that can invalidate an existing caller, and therefore any
#: documentation describing that call. Derived from the kind alone so severity
#: never depends on how a rule happened to be written.
_BREAKING_KINDS: frozenset[ChangeKind] = frozenset(
    {
        ChangeKind.SYMBOL_REMOVED,
        ChangeKind.SYMBOL_RENAMED,
        ChangeKind.SYMBOL_KIND_CHANGED,
        ChangeKind.PARAMETER_REMOVED,
        ChangeKind.PARAMETER_RENAMED,
        ChangeKind.PARAMETER_REORDERED,
        ChangeKind.PARAMETER_KIND_CHANGED,
    }
)

#: Changes that alter an interface without necessarily breaking a caller. They
#: still falsify documentation that states the old value.
_INTERFACE_KINDS: frozenset[ChangeKind] = _BREAKING_KINDS | {
    ChangeKind.PARAMETER_ADDED,
    ChangeKind.DEFAULT_CHANGED,
    ChangeKind.ANNOTATION_CHANGED,
    ChangeKind.RETURN_TYPE_CHANGED,
    ChangeKind.CONSTANT_VALUE_CHANGED,
}


@dataclass(frozen=True, slots=True)
class SemanticChange:
    """One classified difference, attributed to a symbol.

    Attributes:
        kind: What changed.
        qualified_name: The affected symbol, named as at the *head* revision -
            except for :attr:`ChangeKind.SYMBOL_REMOVED`, where only the base
            name exists.
        location: Where the change is observable, at head where possible.
        target: The nested element affected, such as a parameter name.
        before: Source text of the previous state, when meaningful.
        after: Source text of the new state, when meaningful.
        previous_qualified_name: Populated for renames.
    """

    kind: ChangeKind
    qualified_name: str
    location: SourceLocation | None = None
    target: str | None = None
    before: str | None = None
    after: str | None = None
    previous_qualified_name: str | None = None

    def __post_init__(self) -> None:
        if not self.qualified_name.strip():
            raise DomainValidationError("Change must name a symbol", kind=self.kind.value)
        if self.kind is ChangeKind.SYMBOL_RENAMED and not self.previous_qualified_name:
            raise DomainValidationError(
                "A rename must record the previous qualified name",
                qualified_name=self.qualified_name,
            )

    @property
    def is_breaking(self) -> bool:
        """Whether this change can invalidate an existing caller."""
        return self.kind in _BREAKING_KINDS

    @property
    def affects_interface(self) -> bool:
        """Whether this change alters the documented public interface."""
        return self.kind in _INTERFACE_KINDS

    def describe(self) -> str:
        """Return a one-line human description, used in evidence text."""
        subject = f"{self.qualified_name}.{self.target}" if self.target else self.qualified_name
        if self.before is not None and self.after is not None:
            return f"{self.kind.value}: {subject} ({self.before} -> {self.after})"
        if self.after is not None:
            return f"{self.kind.value}: {subject} ({self.after})"
        return f"{self.kind.value}: {subject}"


@dataclass(frozen=True, slots=True)
class ChangeSet:
    """Every semantic change between a base and a head revision."""

    changes: tuple[SemanticChange, ...] = ()
    base_revision: str | None = None
    head_revision: str | None = None
    _by_symbol: Mapping[str, tuple[SemanticChange, ...]] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        grouped: dict[str, list[SemanticChange]] = {}
        for change in self.changes:
            grouped.setdefault(change.qualified_name, []).append(change)
            if change.previous_qualified_name:
                # A rename must also be discoverable by the name the
                # documentation still uses; that is the whole point of detecting it.
                grouped.setdefault(change.previous_qualified_name, []).append(change)
        object.__setattr__(
            self,
            "_by_symbol",
            MappingProxyType({key: tuple(value) for key, value in grouped.items()}),
        )

    @classmethod
    def build(
        cls,
        changes: Sequence[SemanticChange] = (),
        *,
        base_revision: str | None = None,
        head_revision: str | None = None,
    ) -> ChangeSet:
        """Return a change set with deterministic ordering."""

        def sort_key(change: SemanticChange) -> tuple[str, str, str]:
            return (change.qualified_name, change.kind.value, change.target or "")

        ordered = tuple(sorted(changes, key=sort_key))
        return cls(changes=ordered, base_revision=base_revision, head_revision=head_revision)

    def for_symbol(self, qualified_name: str) -> tuple[SemanticChange, ...]:
        """Return changes affecting ``qualified_name``, including renames of it."""
        return self._by_symbol.get(qualified_name, ())

    @property
    def affected_symbols(self) -> frozenset[str]:
        """Every symbol name touched, under both old and new names."""
        return frozenset(self._by_symbol)

    @property
    def breaking(self) -> tuple[SemanticChange, ...]:
        """Changes that can invalidate an existing caller."""
        return tuple(change for change in self.changes if change.is_breaking)

    def __iter__(self) -> Iterator[SemanticChange]:
        return iter(self.changes)

    def __len__(self) -> int:
        return len(self.changes)

    def __bool__(self) -> bool:
        return bool(self.changes)
