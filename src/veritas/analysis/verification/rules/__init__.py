"""The rules, and the default set a run is wired with.

Each module holds one rule and the reasoning that justifies its limits. Nothing
here dispatches: :class:`~veritas.analysis.verification.registry.RuleRegistry`
does that, from what each rule declares about itself.

:data:`DEFAULT_RULES` is the composition root's suggestion, not a requirement. It
is disjoint by claim kind - one rule answers each - which is a property of this
tuple rather than a constraint the registry imposes, so a second rule for an
existing kind is a wiring decision rather than a redesign.
"""

from typing import Final

from veritas.analysis.verification.rules.base import VerificationRule
from veritas.analysis.verification.rules.constants import ConstantValueRule
from veritas.analysis.verification.rules.defaults import DefaultValueRule
from veritas.analysis.verification.rules.examples import UsageExampleRule
from veritas.analysis.verification.rules.existence import SymbolExistenceRule
from veritas.analysis.verification.rules.parameters import ParameterExistsRule
from veritas.analysis.verification.rules.returns import ReturnTypeRule
from veritas.analysis.verification.rules.routes import RouteRule
from veritas.analysis.verification.rules.signature import SignatureRule

__all__ = [
    "DEFAULT_RULES",
    "ConstantValueRule",
    "DefaultValueRule",
    "ParameterExistsRule",
    "ReturnTypeRule",
    "RouteRule",
    "SignatureRule",
    "SymbolExistenceRule",
    "UsageExampleRule",
    "VerificationRule",
]

#: Every rule Veritas ships, in rule-id order.
DEFAULT_RULES: Final[tuple[VerificationRule, ...]] = (
    SignatureRule(),
    ParameterExistsRule(),
    DefaultValueRule(),
    ReturnTypeRule(),
    ConstantValueRule(),
    SymbolExistenceRule(),
    RouteRule(),
    UsageExampleRule(),
)
