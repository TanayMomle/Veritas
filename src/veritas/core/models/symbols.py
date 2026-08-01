"""The symbol table: Veritas's oracle for what the code actually says.

Documentation makes assertions. Verification answers them against a
:class:`SymbolTable` built from the source tree, never against an embedding and
never against an LLM's opinion. Everything in this module therefore models what
a parser can observe with certainty.

Annotations, defaults and constant values are stored as **source text**, not as
evaluated objects. Veritas must compare what is written in the code to what is
written in the documentation; evaluating a default would lose exactly the
information the comparison needs (``timeout=DEFAULT_TIMEOUT`` and ``timeout=30``
are different claims even when they are the same number), and it would mean
importing untrusted repository code, which Veritas never does.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

from veritas.core.models.location import SourceLocation
from veritas.shared.errors import DomainValidationError
from veritas.shared.text import normalize_symbol_reference

__all__ = [
    "Parameter",
    "ParameterKind",
    "Signature",
    "Symbol",
    "SymbolKind",
    "SymbolTable",
]


class SymbolKind(StrEnum):
    """What a symbol is.

    ``ROUTE`` and ``CLI_FLAG`` are first-class rather than derived, because HTTP
    endpoints and command-line flags are among the most frequently documented -
    and most frequently wrong - parts of a public interface.
    """

    MODULE = "module"
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    CONSTANT = "constant"
    ROUTE = "route"
    CLI_FLAG = "cli_flag"


class ParameterKind(StrEnum):
    """How a parameter may be passed.

    Distinguishing these is what allows Veritas to tell a cosmetic rename from a
    breaking change: renaming a positional-only parameter cannot break a caller,
    renaming a keyword parameter documented by name always can.
    """

    POSITIONAL_ONLY = "positional_only"
    POSITIONAL_OR_KEYWORD = "positional_or_keyword"
    VAR_POSITIONAL = "var_positional"
    KEYWORD_ONLY = "keyword_only"
    VAR_KEYWORD = "var_keyword"


_PARAMETER_ORDER: Mapping[ParameterKind, int] = MappingProxyType(
    {
        ParameterKind.POSITIONAL_ONLY: 0,
        ParameterKind.POSITIONAL_OR_KEYWORD: 1,
        ParameterKind.VAR_POSITIONAL: 2,
        ParameterKind.KEYWORD_ONLY: 3,
        ParameterKind.VAR_KEYWORD: 4,
    }
)

_VARIADIC_KINDS = frozenset({ParameterKind.VAR_POSITIONAL, ParameterKind.VAR_KEYWORD})

_VARIADIC_PREFIX: Mapping[ParameterKind, str] = MappingProxyType(
    {ParameterKind.VAR_POSITIONAL: "*", ParameterKind.VAR_KEYWORD: "**"}
)


@dataclass(frozen=True, slots=True)
class Parameter:
    """One parameter of a callable.

    Attributes:
        name: Identifier as written in the source.
        kind: How the parameter may be passed.
        position: Zero-based ordinal in declaration order.
        annotation: Type annotation source text, or ``None`` if unannotated.
        default: Default expression source text. ``None`` means the parameter is
            required - a literal ``None`` default is stored as the string
            ``"None"``, so the two cases never collide.
    """

    name: str
    kind: ParameterKind
    position: int
    annotation: str | None = None
    default: str | None = None

    def __post_init__(self) -> None:
        if not self.name or not self.name.isidentifier():
            raise DomainValidationError("Parameter name must be an identifier", name=self.name)
        if self.position < 0:
            raise DomainValidationError(
                "Parameter position must not be negative", name=self.name, position=self.position
            )
        if self.default is not None and self.kind in _VARIADIC_KINDS:
            raise DomainValidationError(
                "Variadic parameters cannot have a default", name=self.name, kind=self.kind.value
            )

    @property
    def is_required(self) -> bool:
        """Whether a caller must supply this parameter."""
        return self.default is None and self.kind not in _VARIADIC_KINDS

    def render(self) -> str:
        """Return the parameter as it would appear in a signature."""
        prefix = _VARIADIC_PREFIX.get(self.kind, "")
        rendered = f"{prefix}{self.name}"
        if self.annotation is not None:
            rendered = f"{rendered}: {self.annotation}"
        if self.default is not None:
            # PEP 8: spaces around the equals sign only when annotated.
            separator = " = " if self.annotation is not None else "="
            rendered = f"{rendered}{separator}{self.default}"
        return rendered


@dataclass(frozen=True, slots=True)
class Signature:
    """The callable interface of a function or method."""

    parameters: tuple[Parameter, ...] = ()
    return_annotation: str | None = None
    is_async: bool = False

    def __post_init__(self) -> None:
        self._validate_names()
        self._validate_ordering()

    def _validate_names(self) -> None:
        names = [parameter.name for parameter in self.parameters]
        if len(set(names)) != len(names):
            raise DomainValidationError("Duplicate parameter names in signature", names=names)
        positions = [parameter.position for parameter in self.parameters]
        if positions != list(range(len(self.parameters))):
            raise DomainValidationError(
                "Parameter positions must be contiguous and in declaration order",
                positions=positions,
            )

    def _validate_ordering(self) -> None:
        ranks = [_PARAMETER_ORDER[parameter.kind] for parameter in self.parameters]
        if ranks != sorted(ranks):
            raise DomainValidationError(
                "Parameters are not in a legal declaration order",
                kinds=[parameter.kind.value for parameter in self.parameters],
            )
        for variadic in _VARIADIC_KINDS:
            if sum(1 for parameter in self.parameters if parameter.kind is variadic) > 1:
                raise DomainValidationError(
                    "A signature may declare at most one variadic parameter of each kind",
                    kind=variadic.value,
                )

    @property
    def names(self) -> tuple[str, ...]:
        """Parameter names in declaration order."""
        return tuple(parameter.name for parameter in self.parameters)

    @property
    def required(self) -> tuple[Parameter, ...]:
        """Parameters a caller must supply."""
        return tuple(parameter for parameter in self.parameters if parameter.is_required)

    def parameter(self, name: str) -> Parameter | None:
        """Return the parameter called ``name``, or ``None``."""
        for parameter in self.parameters:
            if parameter.name == name:
                return parameter
        return None

    def render(self, *, name: str = "") -> str:
        """Return the signature as source text, optionally prefixed by ``name``."""
        rendered = f"{name}({', '.join(p.render() for p in self.parameters)})"
        if self.return_annotation is not None:
            rendered = f"{rendered} -> {self.return_annotation}"
        return f"async {rendered}" if self.is_async else rendered


@dataclass(frozen=True, slots=True)
class Symbol:
    """A single named entity observed in the source tree.

    Attributes:
        qualified_name: Dotted path that uniquely identifies the symbol within
            the repository, for example ``veritas.core.models.Signature.render``.
        kind: What the symbol is.
        location: Where it is declared.
        signature: Callable interface, for functions, methods and routes.
        value: Source text of the bound value, for constants and CLI flags.
        docstring: Attached documentation, if any.
        body_hash: Digest of the normalised implementation body. Lets the diff
            layer detect that behaviour changed even when the signature did not.
        decorators: Decorator source text in declaration order.
        is_public: Whether the symbol is part of the documented surface.
            Documentation is only expected to describe public symbols, so this
            gates both extraction effort and finding severity.
    """

    qualified_name: str
    kind: SymbolKind
    location: SourceLocation
    signature: Signature | None = None
    value: str | None = None
    docstring: str | None = None
    body_hash: str | None = None
    decorators: tuple[str, ...] = ()
    is_public: bool = True

    def __post_init__(self) -> None:
        if not self.qualified_name or self.qualified_name != self.qualified_name.strip():
            raise DomainValidationError(
                "Qualified name must be non-empty and unpadded", qualified_name=self.qualified_name
            )
        if self.kind is SymbolKind.CONSTANT and self.signature is not None:
            raise DomainValidationError(
                "A constant cannot carry a signature", qualified_name=self.qualified_name
            )

    @property
    def name(self) -> str:
        """The final segment of the qualified name."""
        return self.qualified_name.rpartition(".")[2]

    @property
    def parent(self) -> str | None:
        """The qualified name of the enclosing scope, if any."""
        head, separator, _ = self.qualified_name.rpartition(".")
        return head if separator else None

    def render(self) -> str:
        """Return a one-line human description used in findings and evidence."""
        if self.signature is not None:
            return self.signature.render(name=self.qualified_name)
        if self.value is not None:
            return f"{self.qualified_name} = {self.value}"
        return self.qualified_name


@dataclass(frozen=True, slots=True)
class SymbolTable:
    """An immutable index of every symbol observed at one revision.

    Construct with :meth:`build`, which rejects duplicate qualified names and
    prepares the lookup indexes.
    """

    symbols: tuple[Symbol, ...]
    revision: str | None = None
    _by_name: Mapping[str, Symbol] = field(init=False, repr=False, compare=False)
    _by_suffix: Mapping[str, tuple[Symbol, ...]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        by_name: dict[str, Symbol] = {}
        for symbol in self.symbols:
            if symbol.qualified_name in by_name:
                raise DomainValidationError(
                    "Duplicate qualified name in symbol table",
                    qualified_name=symbol.qualified_name,
                )
            by_name[symbol.qualified_name] = symbol

        # Documentation rarely spells a symbol out in full: a README writes
        # `fetch()` or `Client.fetch`, not `mypkg.client.Client.fetch`. Indexing
        # every dotted suffix turns that into an O(1) lookup and, just as
        # importantly, makes ambiguity explicit instead of silently guessing.
        by_suffix: dict[str, list[Symbol]] = {}
        for symbol in self.symbols:
            segments = symbol.qualified_name.split(".")
            for index in range(len(segments)):
                by_suffix.setdefault(".".join(segments[index:]), []).append(symbol)

        object.__setattr__(self, "_by_name", MappingProxyType(by_name))
        object.__setattr__(
            self,
            "_by_suffix",
            MappingProxyType({key: tuple(value) for key, value in by_suffix.items()}),
        )

    @classmethod
    def build(cls, symbols: Sequence[Symbol] = (), *, revision: str | None = None) -> SymbolTable:
        """Return a table over ``symbols``, ordered deterministically."""
        ordered = tuple(sorted(symbols, key=lambda symbol: symbol.qualified_name))
        return cls(symbols=ordered, revision=revision)

    def get(self, qualified_name: str) -> Symbol | None:
        """Return the symbol with this exact qualified name, or ``None``."""
        return self._by_name.get(qualified_name)

    def resolve(self, reference: str) -> tuple[Symbol, ...]:
        """Resolve a reference as written in documentation.

        Returns every candidate, and leaves the decision to the caller:

        * empty  - the reference names nothing that exists (a finding in itself)
        * one    - resolved
        * many   - ambiguous; the verifier must not guess, because a wrong guess
          produces a confident and false claim of broken documentation
        """
        normalized = normalize_symbol_reference(reference)
        if not normalized:
            return ()
        exact = self._by_name.get(normalized)
        if exact is not None:
            return (exact,)
        return self._by_suffix.get(normalized, ())

    def by_kind(self, kind: SymbolKind) -> tuple[Symbol, ...]:
        """Return every symbol of the given kind, in qualified-name order."""
        return tuple(symbol for symbol in self.symbols if symbol.kind is kind)

    @property
    def qualified_names(self) -> frozenset[str]:
        """Every qualified name present in this table."""
        return frozenset(self._by_name)

    def __contains__(self, qualified_name: object) -> bool:
        return isinstance(qualified_name, str) and qualified_name in self._by_name

    def __iter__(self) -> Iterator[Symbol]:
        return iter(self.symbols)

    def __len__(self) -> int:
        return len(self.symbols)
