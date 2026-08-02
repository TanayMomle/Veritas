"""Comparing two versions of one callable's interface.

This is where the headline finding comes from: a documented call is false
because a parameter was renamed, or its default moved, or it stopped being
positional. Every conclusion is drawn from the declaration alone.

Two rules keep the output honest:

* **A rename is only recognised when it is unambiguous.** One parameter gone
  and one arrived, at the same position and of the same kind, is a rename.
  Anything less certain is reported as a removal and an addition, which is
  weaker but true. Guessing produces a confident finding about the wrong
  parameter, and that is the failure mode Veritas exists to avoid.
* **Reordering is only reported when it can break a caller.** Keyword-only
  parameters have no order a caller depends on, so shuffling them is not a
  change; reporting it would train reviewers to ignore the ones that matter.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING, Final

from veritas.core.models.changes import ChangeKind, SemanticChange
from veritas.core.models.symbols import Parameter, ParameterKind, Signature

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from veritas.core.models.location import SourceLocation

__all__ = ["diff_signatures"]

#: Kinds a caller may pass positionally, and therefore the only ones whose
#: relative order is part of the contract.
_ORDERED_KINDS: Final[frozenset[ParameterKind]] = frozenset(
    {ParameterKind.POSITIONAL_ONLY, ParameterKind.POSITIONAL_OR_KEYWORD}
)

_Pair = tuple[Parameter, Parameter]
#: One attribute-level difference: ``(kind, parameter name, before, after)``.
_Delta = tuple[ChangeKind, str, str | None, str | None]


def diff_signatures(
    base: Signature,
    head: Signature,
    *,
    qualified_name: str,
    location: SourceLocation | None = None,
    previous_qualified_name: str | None = None,
) -> tuple[SemanticChange, ...]:
    """Return every classified difference between two signatures.

    Args:
        base: The signature at the base revision.
        head: The signature at the head revision.
        qualified_name: The symbol the changes are attributed to, named as at
            head.
        location: Where the head declaration is, for citation.
        previous_qualified_name: Set when the symbol was also renamed, so the
            changes remain discoverable under the name documentation still uses.
    """

    def change(
        kind: ChangeKind,
        *,
        target: str | None = None,
        before: str | None = None,
        after: str | None = None,
    ) -> SemanticChange:
        return SemanticChange(
            kind=kind,
            qualified_name=qualified_name,
            location=location,
            target=target,
            before=before,
            after=after,
            previous_qualified_name=previous_qualified_name,
        )

    pairs, renames, removed, added = _match(base, head)

    changes = [
        change(ChangeKind.PARAMETER_RENAMED, target=old.name, before=old.name, after=new.name)
        for old, new in renames
    ]
    changes.extend(
        change(ChangeKind.PARAMETER_REMOVED, target=parameter.name, before=parameter.render())
        for parameter in removed
    )
    changes.extend(
        change(ChangeKind.PARAMETER_ADDED, target=parameter.name, after=parameter.render())
        for parameter in added
    )
    changes.extend(
        change(kind, target=target, before=before, after=after)
        for kind, target, before, after in _compare_pairs(pairs)
    )

    order = _reordering(pairs)
    if order is not None:
        changes.append(change(ChangeKind.PARAMETER_REORDERED, before=order[0], after=order[1]))

    if base.return_annotation != head.return_annotation:
        changes.append(
            change(
                ChangeKind.RETURN_TYPE_CHANGED,
                before=base.return_annotation,
                after=head.return_annotation,
            )
        )
    return tuple(changes)


def _match(
    base: Signature, head: Signature
) -> tuple[list[_Pair], list[_Pair], list[Parameter], list[Parameter]]:
    """Pair the parameters of two signatures.

    Returns the matched pairs (by name and by rename), the subset of those pairs
    that are renames, and the parameters left unmatched on each side.
    """
    head_by_name = {parameter.name: parameter for parameter in head.parameters}
    pairs = [
        (parameter, head_by_name[parameter.name])
        for parameter in base.parameters
        if parameter.name in head_by_name
    ]
    matched_names = {parameter.name for parameter, _ in pairs}
    removed = [item for item in base.parameters if item.name not in matched_names]
    added = [item for item in head.parameters if item.name not in matched_names]

    renames = _pair_renames(removed, added)
    renamed_base = {old.name for old, _ in renames}
    renamed_head = {new.name for _, new in renames}
    return (
        [*pairs, *renames],
        renames,
        [item for item in removed if item.name not in renamed_base],
        [item for item in added if item.name not in renamed_head],
    )


def _pair_renames(removed: Sequence[Parameter], added: Sequence[Parameter]) -> list[_Pair]:
    """Pair a departure with an arrival, but only when there is exactly one of each.

    ``fetch(url, timeout=30)`` becoming ``fetch(url, timeout_s=60)`` leaves one
    hole and fills it once, at the same position and of the same kind. That is
    the whole of the evidence, and it is why the rule is this strict:

    * Two parameters renamed at once give two holes and two fillings with
      nothing to say which maps to which, so neither is called a rename.
    * A parameter removed while an unrelated one is added looks identical to a
      rename from the outside, and does happen. Requiring the position and the
      kind to match as well is what keeps the coincidence rare; it cannot make
      it impossible, which is why a rename is only ever the *explanation*
      attached to a finding, never the finding itself.

    Anything not paired is reported as a removal and an addition - weaker
    information, but never the wrong information.
    """
    if len(removed) != 1 or len(added) != 1:
        return []
    departure, arrival = removed[0], added[0]
    if departure.position != arrival.position or departure.kind is not arrival.kind:
        return []
    return [(departure, arrival)]


def _compare_pairs(pairs: Sequence[_Pair]) -> Iterator[_Delta]:
    """Yield the attribute-level differences of every matched pair."""
    for before, after in sorted(pairs, key=lambda pair: pair[1].position):
        if before.kind is not after.kind:
            kinds = (before.kind.value, after.kind.value)
            yield (ChangeKind.PARAMETER_KIND_CHANGED, after.name, *kinds)
        if before.annotation != after.annotation:
            yield (ChangeKind.ANNOTATION_CHANGED, after.name, before.annotation, after.annotation)
        if before.default != after.default:
            yield (ChangeKind.DEFAULT_CHANGED, after.name, before.default, after.default)


def _reordering(pairs: Sequence[_Pair]) -> tuple[str, str] | None:
    """Return the before/after ordering if positional parameters were shuffled.

    Compared by base name on both sides, so a rename is not mistaken for a move.
    Parameters that only exist on one side are excluded: inserting a parameter
    shifts every index after it without changing any relative order, and
    reporting that as a reordering would bury the cases that matter.
    """
    ordered = [
        (before, after)
        for before, after in pairs
        if before.kind in _ORDERED_KINDS and after.kind in _ORDERED_KINDS
    ]
    at_base = [before.name for before, _ in sorted(ordered, key=lambda pair: pair[0].position)]
    at_head = [before.name for before, _ in sorted(ordered, key=lambda pair: pair[1].position)]
    if at_base == at_head:
        return None
    return (", ".join(at_base), ", ".join(at_head))
