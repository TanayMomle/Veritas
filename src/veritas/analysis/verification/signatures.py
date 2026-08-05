"""What a documented call binds, and what the declaration actually offers.

Phase 1 indexes ``self`` and ``cls`` because they are written in the signature,
and left the question of how a documented call binds them to this layer
(``docs/progress.md``, debt item 3). This module is that answer, and it is the
single most important false-positive guard in the engine: documentation writes
``client.fetch(url)`` where the code writes ``def fetch(self, url)``, so a
verifier comparing the two naively mismatches by one argument on *every* method.

Two views of one declaration therefore exist, and rules must not confuse them:

``declared``
    The signature exactly as written, receiver included. Every lookup **by
    name** uses this, so documentation that does mention ``self`` still matches
    rather than being reported as a parameter the code does not have.

``bound``
    The signature with the receiver removed, when the documentation spells a
    bound call. Every judgement about **arity and positional order** uses this,
    because that is the shape a reader copying the example actually calls.

The receiver is dropped only when the declaration is a method whose first
parameter is literally ``self`` or ``cls`` and the documented call does not name
it too. A ``@staticmethod`` has no such parameter and loses nothing; a
``@classmethod`` names ``cls`` and loses exactly that.

A documented call on a class - ``Client(url, retries=3)`` - is redirected to the
constructor the class declares. When the class declares none the redirection
fails and the caller abstains: the constructor is then inherited from a base the
symbol table does not record, and nothing here may pretend otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from veritas.core.models.symbols import (
    Parameter,
    ParameterKind,
    Signature,
    Symbol,
    SymbolKind,
    SymbolTable,
)

__all__ = ["CONSTRUCTOR", "RECEIVER_NAMES", "CallableView", "callable_view"]

#: The two names Python's own convention reserves for a bound receiver. Matched
#: literally: a parameter called anything else is an ordinary parameter, however
#: it is used.
RECEIVER_NAMES: Final[frozenset[str]] = frozenset({"self", "cls"})

CONSTRUCTOR: Final = "__init__"

_POSITIONAL_KINDS: Final[frozenset[ParameterKind]] = frozenset(
    {ParameterKind.POSITIONAL_ONLY, ParameterKind.POSITIONAL_OR_KEYWORD}
)


@dataclass(frozen=True, slots=True)
class CallableView:
    """One declaration, seen as documentation calls it.

    Attributes:
        symbol: The declaration that was compared. Not always the symbol the
            claim named - a claim about a class is compared against its
            constructor, and evidence must cite the line that was read.
        declared: The signature as written, receiver included.
        bound: The signature a documented call supplies arguments to.
    """

    symbol: Symbol
    declared: Signature
    bound: Signature

    @property
    def accepts_var_keyword(self) -> bool:
        """Whether ``**kwargs`` makes an undeclared keyword argument legal.

        The guard on every absence verdict: a parameter that is not declared is
        not thereby absent from the interface.
        """
        return any(
            parameter.kind is ParameterKind.VAR_KEYWORD for parameter in self.declared.parameters
        )

    @property
    def accepts_var_positional(self) -> bool:
        """Whether ``*args`` makes the positional arity unbounded."""
        return any(
            parameter.kind is ParameterKind.VAR_POSITIONAL
            for parameter in self.declared.parameters
        )

    @property
    def positional_capacity(self) -> int:
        """How many positional arguments a bound call may pass."""
        return sum(
            1 for parameter in self.bound.parameters if parameter.kind in _POSITIONAL_KINDS
        )

    @property
    def positional_names(self) -> tuple[str, ...]:
        """Names of the positional-capable parameters, in declaration order."""
        return tuple(
            parameter.name
            for parameter in self.bound.parameters
            if parameter.kind in _POSITIONAL_KINDS
        )

    def parameter(self, name: str) -> Parameter | None:
        """Return the parameter called ``name`` as written, or ``None``."""
        return self.declared.parameter(name)


def callable_view(
    symbol: Symbol, table: SymbolTable, *, documented: Signature | None = None
) -> CallableView | None:
    """Return the callable ``symbol`` denotes, or ``None`` if it denotes none.

    Args:
        symbol: The symbol a claim's subject resolved to.
        table: The head symbol table, consulted only to find a constructor.
        documented: The signature the documentation spelled, when it spelled
            one. Used solely to decide whether the documented call binds the
            receiver.
    """
    declaration = _declaration(symbol, table)
    if declaration is None or declaration.signature is None:
        return None
    declared = declaration.signature
    receiver = _receiver(declaration, declared)
    bound = _without_receiver(declared) if _binds(receiver, documented) else declared
    return CallableView(symbol=declaration, declared=declared, bound=bound)


def _declaration(symbol: Symbol, table: SymbolTable) -> Symbol | None:
    """Return the declaration a call on ``symbol`` reaches."""
    if symbol.signature is not None:
        return symbol
    if symbol.kind is SymbolKind.CLASS:
        return table.get(f"{symbol.qualified_name}.{CONSTRUCTOR}")
    return None


def _receiver(symbol: Symbol, signature: Signature) -> Parameter | None:
    """Return the parameter a bound call supplies implicitly, or ``None``."""
    if symbol.kind is not SymbolKind.METHOD or not signature.parameters:
        return None
    first = signature.parameters[0]
    if first.name not in RECEIVER_NAMES or first.kind not in _POSITIONAL_KINDS:
        return None
    return first


def _binds(receiver: Parameter | None, documented: Signature | None) -> bool:
    """Whether the documented call supplies the receiver implicitly."""
    if receiver is None:
        return False
    if documented is not None and documented.parameters:
        # ``Client.fetch(self, url)`` is the unbound spelling, and the author
        # who wrote it is documenting the declaration rather than a call.
        return documented.parameters[0].name not in RECEIVER_NAMES
    return True


def _without_receiver(signature: Signature) -> Signature:
    """Return ``signature`` with its first parameter dropped and positions rebased."""
    return Signature(
        parameters=tuple(
            Parameter(
                name=parameter.name,
                kind=parameter.kind,
                position=position,
                annotation=parameter.annotation,
                default=parameter.default,
            )
            for position, parameter in enumerate(signature.parameters[1:])
        ),
        return_annotation=signature.return_annotation,
        is_async=signature.is_async,
    )
