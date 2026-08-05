"""Which rules answer which claims, decided by declaration rather than by branch.

The alternative this replaces is a function that grows one ``elif`` per claim
kind. It reads acceptably at three kinds and is unreviewable at ten: the
dispatch, the guards and the comparisons end up in one body, adding a rule means
editing the code path of every existing one, and a rule cannot be tested in
isolation because there is no isolated rule.

Here a rule declares the kinds it answers and the registry indexes them. Adding
one is a new class and one more argument to :meth:`of`; nothing already written
changes, which is the property that makes the rule set safe to grow.

Registration is validated, and every check fails at wiring time rather than when
a report is being written:

* a rule id must match ``V<number>-<slug>``, the form findings are suppressed by;
* two rules may not share an id, or the suppression would silence both;
* a rule must answer at least one kind, or it is unreachable.

Several rules may answer one kind. They are dispatched in registration order and
the engine reduces their outcomes deterministically, so the shipped set being
disjoint is a property of the composition root rather than a constraint here.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from veritas.analysis.verification.rules.base import VerificationRule
from veritas.core.models.claims import Claim, ClaimKind
from veritas.core.models.findings import RULE_ID_PATTERN
from veritas.shared.errors import DomainValidationError

__all__ = ["RuleRegistry"]


@dataclass(frozen=True, slots=True)
class RuleRegistry:
    """The rules in play for one run, indexed by the claims they answer."""

    rules: tuple[VerificationRule, ...] = ()
    _by_kind: Mapping[ClaimKind, tuple[VerificationRule, ...]] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        seen: set[str] = set()
        grouped: dict[ClaimKind, list[VerificationRule]] = {}
        for rule in self.rules:
            if not RULE_ID_PATTERN.match(rule.rule_id):
                raise DomainValidationError(
                    "Rule id must match V<number>-<slug>", rule_id=rule.rule_id
                )
            if rule.rule_id in seen:
                raise DomainValidationError(
                    "Two rules share an id, so suppressing one would silence both",
                    rule_id=rule.rule_id,
                )
            if not rule.supported_kinds:
                raise DomainValidationError(
                    "A rule that answers no claim kind can never be dispatched to",
                    rule_id=rule.rule_id,
                )
            seen.add(rule.rule_id)
            for kind in sorted(rule.supported_kinds):
                grouped.setdefault(kind, []).append(rule)
        object.__setattr__(
            self,
            "_by_kind",
            MappingProxyType({key: tuple(value) for key, value in grouped.items()}),
        )

    @classmethod
    def of(cls, *rules: VerificationRule) -> RuleRegistry:
        """Return a registry over ``rules``, in the order they were given."""
        return cls(rules=tuple(rules))

    def rules_for(self, claim: Claim) -> tuple[VerificationRule, ...]:
        """Return every rule that can answer ``claim``, in registration order."""
        return self._by_kind.get(claim.kind, ())

    @property
    def answered_kinds(self) -> frozenset[ClaimKind]:
        """Claim kinds at least one registered rule can answer."""
        return frozenset(self._by_kind)

    def __iter__(self) -> Iterator[VerificationRule]:
        return iter(self.rules)

    def __len__(self) -> int:
        return len(self.rules)
