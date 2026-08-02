"""Reading a callable's interface out of a ``function_definition`` node.

This is the part of the adapter that documentation is checked against most
often, so it models the whole of Python's parameter grammar rather than the
common half: positional-only markers, the bare ``*`` separator, variadics, and
annotations with or without defaults.

Annotations and defaults are captured as **source text**. ``timeout=DEFAULT``
and ``timeout=30`` are different claims even when they evaluate to the same
number, and evaluating either would mean executing the repository under
analysis. ``self`` and ``cls`` are kept: they are written in the signature, and
deciding how a documented call binds them is a verification question, not a
parsing one.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from veritas.adapters.parsing.nodes import child_of_type, field_of, named_children, text_of
from veritas.core.models.symbols import Parameter, ParameterKind, Signature

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from tree_sitter import Node

__all__ = ["build_signature"]

_POSITIONAL_SEPARATOR: Final = "positional_separator"
_KEYWORD_SEPARATOR: Final = "keyword_separator"
_LIST_SPLAT: Final = "list_splat_pattern"
_DICTIONARY_SPLAT: Final = "dictionary_splat_pattern"
_TYPED_PARAMETER: Final = "typed_parameter"
_DEFAULT_PARAMETER: Final = "default_parameter"
_TYPED_DEFAULT_PARAMETER: Final = "typed_default_parameter"
_IDENTIFIER: Final = "identifier"
#: The grammar wraps every annotation in a node of this type, which is how the
#: annotated name is told apart from the annotation inside ``name: T``.
_ANNOTATION: Final = "type"

_SPLAT_KINDS: Final[dict[str, ParameterKind]] = {
    _LIST_SPLAT: ParameterKind.VAR_POSITIONAL,
    _DICTIONARY_SPLAT: ParameterKind.VAR_KEYWORD,
}


@dataclass(slots=True)
class _Draft:
    """A parameter under construction.

    Mutable because ``/`` is read *after* the parameters it applies to: the
    separator retroactively makes everything before it positional-only.
    """

    name: str
    kind: ParameterKind
    annotation: str | None = None
    default: str | None = None


def build_signature(definition: Node, data: bytes) -> Signature:
    """Return the signature declared by a ``function_definition`` node.

    Raises:
        DomainValidationError: If the declaration is not a legal signature - a
            duplicate parameter name, for instance. Python would reject the file
            too, so the caller turns this into a per-file parse failure.
    """
    drafts = _draft_parameters(field_of(definition, "parameters"), data)
    return_type = field_of(definition, "return_type")
    return Signature(
        parameters=tuple(
            Parameter(
                name=draft.name,
                kind=draft.kind,
                position=position,
                annotation=draft.annotation,
                default=draft.default,
            )
            for position, draft in enumerate(drafts)
        ),
        return_annotation=text_of(return_type, data) if return_type is not None else None,
        is_async=child_of_type(definition, "async") is not None,
    )


def _draft_parameters(parameters: Node | None, data: bytes) -> list[_Draft]:
    """Return one draft per declared parameter, in declaration order."""
    if parameters is None:
        return []

    drafts: list[_Draft] = []
    keyword_only = False
    for child in named_children(parameters):
        if child.type == _POSITIONAL_SEPARATOR:
            _apply_positional_only(drafts)
            continue
        if child.type == _KEYWORD_SEPARATOR:
            keyword_only = True
            continue

        draft = _draft_parameter(child, data, keyword_only=keyword_only)
        if draft is None:
            continue
        # Everything declared after ``*args`` can only be passed by keyword,
        # exactly as if a bare ``*`` had been written there.
        keyword_only = keyword_only or draft.kind is ParameterKind.VAR_POSITIONAL
        drafts.append(draft)
    return drafts


def _apply_positional_only(drafts: list[_Draft]) -> None:
    """Mark every parameter declared before a ``/`` as positional-only."""
    for draft in drafts:
        if draft.kind is ParameterKind.POSITIONAL_OR_KEYWORD:
            draft.kind = ParameterKind.POSITIONAL_ONLY


def _draft_parameter(node: Node, data: bytes, *, keyword_only: bool) -> _Draft | None:
    """Return a draft for one parameter node, or ``None`` if it is not one.

    ``None`` covers shapes that cannot occur in Python 3 - a tuple parameter,
    say - which a lenient grammar may still produce.
    """
    if node.type == _IDENTIFIER:
        kind = ParameterKind.KEYWORD_ONLY if keyword_only else ParameterKind.POSITIONAL_OR_KEYWORD
        return _Draft(name=text_of(node, data), kind=kind)

    splat_kind = _SPLAT_KINDS.get(node.type)
    if splat_kind is not None:
        name = child_of_type(node, _IDENTIFIER)
        return None if name is None else _Draft(name=text_of(name, data), kind=splat_kind)

    if node.type == _TYPED_PARAMETER:
        return _draft_typed_parameter(node, data, keyword_only=keyword_only)

    if node.type in {_DEFAULT_PARAMETER, _TYPED_DEFAULT_PARAMETER}:
        return _draft_default_parameter(node, data, keyword_only=keyword_only)

    return None


def _draft_typed_parameter(node: Node, data: bytes, *, keyword_only: bool) -> _Draft | None:
    """Draft ``name: annotation``, which also wraps ``*args: T`` and ``**kw: T``."""
    annotation = field_of(node, "type")
    inner = next((child for child in named_children(node) if child.type != _ANNOTATION), None)
    if inner is None:
        return None
    draft = _draft_parameter(inner, data, keyword_only=keyword_only)
    if draft is not None and annotation is not None:
        draft.annotation = text_of(annotation, data)
    return draft


def _draft_default_parameter(node: Node, data: bytes, *, keyword_only: bool) -> _Draft | None:
    """Draft ``name=value`` and ``name: annotation = value``."""
    name = field_of(node, "name")
    value = field_of(node, "value")
    if name is None or name.type != _IDENTIFIER or value is None:
        return None
    annotation = field_of(node, "type")
    kind = ParameterKind.KEYWORD_ONLY if keyword_only else ParameterKind.POSITIONAL_OR_KEYWORD
    return _Draft(
        name=text_of(name, data),
        kind=kind,
        annotation=text_of(annotation, data) if annotation is not None else None,
        default=text_of(value, data),
    )
