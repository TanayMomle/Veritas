"""Why a rule concluded what it concluded, as a code rather than a sentence.

A finding's ``message`` is the line a reviewer reads, and it is the one place a
deterministic engine could quietly stop being deterministic: a rule that formats
its own explanation is a rule that can say anything, and nothing downstream can
check that what it said follows from what it saw.

So no rule writes prose. A rule emits a :class:`Reason` - an enumerated
:class:`ReasonCode` plus the structured operands it observed - and the message is
rendered from a fixed template table below. Adding an explanation means adding a
code and a template, which is a diff a reviewer can read, rather than a string
literal buried in a branch.

Two invariants are enforced at construction and pinned by tests:

* every code has a template, and every placeholder in that template is supplied;
* every code declares the verdict it belongs to, so
  :class:`~veritas.analysis.verification.outcomes.Outcome` can refuse a rule that
  reports a contradiction under a reason that means agreement.

The third column of :data:`REASON_VERDICTS` is ``None`` for the abstentions.
That is not a gap - it is the taxonomy of everything Veritas declined to answer,
and it is the whole content of an ``UNVERIFIABLE`` finding.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from string import Formatter
from types import MappingProxyType
from typing import Final

from veritas.core.models.findings import Verdict
from veritas.shared.errors import DomainValidationError

__all__ = ["REASON_TEMPLATES", "REASON_VERDICTS", "Reason", "ReasonCode"]


class ReasonCode(StrEnum):
    """The complete set of conclusions a rule may reach."""

    # -- contradictions ----------------------------------------------------
    SYMBOL_REMOVED = "symbol_removed"
    SYMBOL_RENAMED = "symbol_renamed"
    PARAMETER_ABSENT = "parameter_absent"
    PARAMETER_RENAMED = "parameter_renamed"
    PARAMETER_REMOVED = "parameter_removed"
    PARAMETER_REORDERED = "parameter_reordered"
    ARITY_EXCEEDED = "arity_exceeded"
    DEFAULT_MISMATCH = "default_mismatch"
    DEFAULT_ABSENT = "default_absent"
    RETURN_TYPE_MISMATCH = "return_type_mismatch"
    CONSTANT_MISMATCH = "constant_mismatch"
    ROUTE_ABSENT = "route_absent"

    # -- agreements --------------------------------------------------------
    SYMBOL_PRESENT = "symbol_present"
    SIGNATURE_AGREES = "signature_agrees"
    PARAMETER_PRESENT = "parameter_present"
    DEFAULT_AGREES = "default_agrees"
    RETURN_TYPE_AGREES = "return_type_agrees"
    CONSTANT_AGREES = "constant_agrees"
    ROUTE_PRESENT = "route_present"
    EXAMPLE_RESOLVES = "example_resolves"

    # -- abstentions -------------------------------------------------------
    AMBIGUOUS_REFERENCE = "ambiguous_reference"
    UNRESOLVED_IN_SCOPE = "unresolved_in_scope"
    UNRESOLVED_UNOWNED = "unresolved_unowned"
    NOT_CALLABLE = "not_callable"
    NOT_A_CONSTANT = "not_a_constant"
    NOT_A_ROUTE_HANDLER = "not_a_route_handler"
    ABSORBED_BY_VAR_KEYWORD = "absorbed_by_var_keyword"
    VALUE_NOT_COMPARABLE = "value_not_comparable"
    TYPE_NOT_COMPARABLE = "type_not_comparable"
    DEFAULT_NOT_APPLICABLE = "default_not_applicable"
    NO_DECLARED_VALUE = "no_declared_value"
    NO_RETURN_ANNOTATION = "no_return_annotation"
    POSITIONAL_PLACEHOLDER = "positional_placeholder"
    PARAMETER_ABSENT_DEFERRED = "parameter_absent_deferred"
    NOT_DETERMINISTIC = "not_deterministic"
    NO_RULE = "no_rule"


#: What each code concludes. ``None`` means the rule declined to conclude
#: anything, which the engine reports as ``UNVERIFIABLE``.
REASON_VERDICTS: Final[Mapping[ReasonCode, Verdict | None]] = MappingProxyType(
    {
        ReasonCode.SYMBOL_REMOVED: Verdict.VERIFIED_BROKEN,
        ReasonCode.SYMBOL_RENAMED: Verdict.VERIFIED_BROKEN,
        ReasonCode.PARAMETER_ABSENT: Verdict.VERIFIED_BROKEN,
        ReasonCode.PARAMETER_RENAMED: Verdict.VERIFIED_BROKEN,
        ReasonCode.PARAMETER_REMOVED: Verdict.VERIFIED_BROKEN,
        ReasonCode.PARAMETER_REORDERED: Verdict.VERIFIED_BROKEN,
        ReasonCode.ARITY_EXCEEDED: Verdict.VERIFIED_BROKEN,
        ReasonCode.DEFAULT_MISMATCH: Verdict.VERIFIED_BROKEN,
        ReasonCode.DEFAULT_ABSENT: Verdict.VERIFIED_BROKEN,
        ReasonCode.RETURN_TYPE_MISMATCH: Verdict.VERIFIED_BROKEN,
        ReasonCode.CONSTANT_MISMATCH: Verdict.VERIFIED_BROKEN,
        ReasonCode.ROUTE_ABSENT: Verdict.VERIFIED_BROKEN,
        ReasonCode.SYMBOL_PRESENT: Verdict.VERIFIED_CONSISTENT,
        ReasonCode.SIGNATURE_AGREES: Verdict.VERIFIED_CONSISTENT,
        ReasonCode.PARAMETER_PRESENT: Verdict.VERIFIED_CONSISTENT,
        ReasonCode.DEFAULT_AGREES: Verdict.VERIFIED_CONSISTENT,
        ReasonCode.RETURN_TYPE_AGREES: Verdict.VERIFIED_CONSISTENT,
        ReasonCode.CONSTANT_AGREES: Verdict.VERIFIED_CONSISTENT,
        ReasonCode.ROUTE_PRESENT: Verdict.VERIFIED_CONSISTENT,
        ReasonCode.EXAMPLE_RESOLVES: Verdict.VERIFIED_CONSISTENT,
        ReasonCode.AMBIGUOUS_REFERENCE: None,
        ReasonCode.UNRESOLVED_IN_SCOPE: None,
        ReasonCode.UNRESOLVED_UNOWNED: None,
        ReasonCode.NOT_CALLABLE: None,
        ReasonCode.NOT_A_CONSTANT: None,
        ReasonCode.NOT_A_ROUTE_HANDLER: None,
        ReasonCode.ABSORBED_BY_VAR_KEYWORD: None,
        ReasonCode.VALUE_NOT_COMPARABLE: None,
        ReasonCode.TYPE_NOT_COMPARABLE: None,
        ReasonCode.DEFAULT_NOT_APPLICABLE: None,
        ReasonCode.NO_DECLARED_VALUE: None,
        ReasonCode.NO_RETURN_ANNOTATION: None,
        ReasonCode.POSITIONAL_PLACEHOLDER: None,
        ReasonCode.PARAMETER_ABSENT_DEFERRED: None,
        ReasonCode.NOT_DETERMINISTIC: None,
        ReasonCode.NO_RULE: None,
    }
)


#: One line per code. Placeholders name the operands a rule must supply; nothing
#: else may appear in a finding's message.
REASON_TEMPLATES: Final[Mapping[ReasonCode, str]] = MappingProxyType(
    {
        ReasonCode.SYMBOL_REMOVED: (
            "{subject} was declared as {previous} at the base revision and is declared nowhere "
            "at head."
        ),
        ReasonCode.SYMBOL_RENAMED: "{subject} was renamed to {actual}.",
        ReasonCode.PARAMETER_ABSENT: "{symbol} declares no parameter named {target}.",
        ReasonCode.PARAMETER_RENAMED: "Parameter {target} of {symbol} was renamed to {actual}.",
        ReasonCode.PARAMETER_REMOVED: "Parameter {target} was removed from {symbol}.",
        ReasonCode.PARAMETER_REORDERED: (
            "{symbol} declares the documented parameters in the order {actual}, not {documented}."
        ),
        ReasonCode.ARITY_EXCEEDED: (
            "{symbol} accepts at most {actual} positional arguments; the documented call passes "
            "{documented}."
        ),
        ReasonCode.DEFAULT_MISMATCH: (
            "Parameter {target} of {symbol} defaults to {actual}, not {documented}."
        ),
        ReasonCode.DEFAULT_ABSENT: (
            "Parameter {target} of {symbol} is required and declares no default, but a default "
            "of {documented} is documented."
        ),
        ReasonCode.RETURN_TYPE_MISMATCH: (
            "{symbol} is annotated to return {actual}, not {documented}."
        ),
        ReasonCode.CONSTANT_MISMATCH: "{symbol} is bound to {actual}, not {documented}.",
        ReasonCode.ROUTE_ABSENT: (
            "{symbol} declares no route {documented}; it declares {actual}."
        ),
        ReasonCode.SYMBOL_PRESENT: "{subject} resolves to {symbol}, which is declared at head.",
        ReasonCode.SIGNATURE_AGREES: "The documented call matches the signature of {symbol}.",
        ReasonCode.PARAMETER_PRESENT: "{symbol} declares parameter {target}.",
        ReasonCode.DEFAULT_AGREES: "Parameter {target} of {symbol} defaults to {actual}.",
        ReasonCode.RETURN_TYPE_AGREES: "{symbol} is annotated to return {actual}.",
        ReasonCode.CONSTANT_AGREES: "{symbol} is bound to {actual}.",
        ReasonCode.ROUTE_PRESENT: "{symbol} declares route {documented}.",
        ReasonCode.EXAMPLE_RESOLVES: "The example calls {symbol}, which is declared and callable.",
        ReasonCode.AMBIGUOUS_REFERENCE: (
            "{subject} matches {count} declarations ({candidates}); choosing between them would "
            "be a guess."
        ),
        ReasonCode.UNRESOLVED_IN_SCOPE: (
            "{subject} is rooted in {root}, which this repository declares, but it matches no "
            "indexed symbol and no recorded change accounts for its absence."
        ),
        ReasonCode.UNRESOLVED_UNOWNED: (
            "{subject} matches no indexed symbol, and {root} is not a package this repository "
            "declares."
        ),
        ReasonCode.NOT_CALLABLE: (
            "{subject} resolves to {symbol}, which declares no signature to compare against."
        ),
        ReasonCode.NOT_A_CONSTANT: (
            "{subject} resolves to {symbol}, which is a {kind} rather than a constant."
        ),
        ReasonCode.NOT_A_ROUTE_HANDLER: (
            "{symbol} declares no route at all, so a route registered where the parser cannot "
            "see it is indistinguishable from one that is gone."
        ),
        ReasonCode.ABSORBED_BY_VAR_KEYWORD: (
            "{symbol} accepts arbitrary keyword arguments, so {target} cannot be shown to be "
            "absent from its interface."
        ),
        ReasonCode.VALUE_NOT_COMPARABLE: (
            "The documented value {documented} and the declared value {actual} are not both "
            "literals, so comparing them would compare spellings rather than values."
        ),
        ReasonCode.TYPE_NOT_COMPARABLE: (
            "The documented type {documented} and the declared type {actual} are not both simple "
            "type expressions."
        ),
        ReasonCode.DEFAULT_NOT_APPLICABLE: (
            "{target} of {symbol} is a variadic parameter, which cannot carry a default."
        ),
        ReasonCode.NO_DECLARED_VALUE: (
            "{symbol} is declared without a bound value, so the documented value contradicts "
            "nothing."
        ),
        ReasonCode.NO_RETURN_ANNOTATION: (
            "{symbol} declares no return annotation, so the documented return type contradicts "
            "nothing."
        ),
        ReasonCode.POSITIONAL_PLACEHOLDER: (
            "The documented positional argument {target} names no parameter of {symbol}; a "
            "positional argument in documentation is a placeholder, not an assertion about a "
            "name."
        ),
        ReasonCode.PARAMETER_ABSENT_DEFERRED: (
            "{symbol} declares no parameter named {target}; the claim that the parameter exists "
            "carries that finding."
        ),
        ReasonCode.NOT_DETERMINISTIC: (
            "A {kind} claim describes behaviour and cannot be answered from a symbol table."
        ),
        ReasonCode.NO_RULE: "No registered rule can answer a {kind} claim.",
    }
)


@dataclass(frozen=True, slots=True)
class Reason:
    """One conclusion, as a code and the operands that produced it.

    Attributes:
        code: What was concluded.
        details: Ordered ``(key, value)`` operands. Every placeholder the code's
            template names must be present; extra operands are permitted and
            travel with the reason rather than being dropped.
    """

    code: ReasonCode
    details: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        keys = {key for key, _ in self.details}
        if len(keys) != len(self.details):
            raise DomainValidationError(
                "Reason operands must have distinct keys",
                code=self.code.value,
                keys=[key for key, _ in self.details],
            )
        missing = sorted(_placeholders(REASON_TEMPLATES[self.code]) - keys)
        if missing:
            raise DomainValidationError(
                "Reason is missing operands its explanation needs",
                code=self.code.value,
                missing=missing,
            )

    @classmethod
    def of(cls, code: ReasonCode, **details: object) -> Reason:
        """Return a reason, rendering every operand with :func:`str`.

        Keyword order is preserved, so the operands read in the order the rule
        observed them.
        """
        return cls(code=code, details=tuple((key, str(value)) for key, value in details.items()))

    @property
    def verdict(self) -> Verdict | None:
        """The verdict this reason belongs to; ``None`` for an abstention."""
        return REASON_VERDICTS[self.code]

    @property
    def message(self) -> str:
        """The one-line explanation, rendered from the template table."""
        return REASON_TEMPLATES[self.code].format_map(dict(self.details))


def _placeholders(template: str) -> frozenset[str]:
    """Return the operand names ``template`` requires."""
    return frozenset(
        field_name for _, field_name, _, _ in Formatter().parse(template) if field_name
    )
