"""Claims: the assertions documentation makes about code.

A claim is the unit Veritas verifies. Extracting claims - rather than embedding
whole paragraphs - is what makes a verdict citable and reproducible: a claim
names a subject, states a value, and points at the exact text that said so.

:class:`ClaimKind` is ordered by how it is verified. Everything above
:attr:`ClaimKind.PROSE` is answerable from the symbol table with certainty.
``PROSE`` is not, and is the only kind permitted to reach a heuristic verdict.
That boundary is the architecture, not a detail: see
``docs/adr/0001-deterministic-verification.md``.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import Signature
from veritas.shared.errors import DomainValidationError
from veritas.shared.text import normalize_symbol_reference, normalize_whitespace

__all__ = ["Claim", "ClaimKind", "ClaimSet"]


class ClaimKind(StrEnum):
    """What a claim asserts."""

    #: "the ``Client.fetch`` method" - the symbol exists at all.
    SYMBOL_EXISTS = "symbol_exists"
    #: A full documented call signature, such as ``fetch(url, timeout=30)``.
    SIGNATURE = "signature"
    #: A named parameter is part of the interface.
    PARAMETER_EXISTS = "parameter_exists"
    #: A parameter's default value.
    DEFAULT_VALUE = "default_value"
    #: A documented return type.
    RETURN_TYPE = "return_type"
    #: A documented constant value, such as "the default timeout is 30 seconds".
    CONSTANT_VALUE = "constant_value"
    #: A fenced example that calls the documented API.
    USAGE_EXAMPLE = "usage_example"
    #: A documented HTTP endpoint, such as ``POST /v1/users``.
    ROUTE = "route"
    #: A documented command-line flag, such as ``--verbose``.
    CLI_FLAG = "cli_flag"
    #: Free text describing behaviour. Not answerable from an AST.
    PROSE = "prose"


@dataclass(frozen=True, slots=True)
class _Requirements:
    """Which optional fields a claim kind must populate to be well formed."""

    value: bool = False
    signature: bool = False
    target: bool = False


_REQUIREMENTS: Mapping[ClaimKind, _Requirements] = MappingProxyType(
    {
        ClaimKind.SYMBOL_EXISTS: _Requirements(),
        ClaimKind.SIGNATURE: _Requirements(signature=True),
        ClaimKind.PARAMETER_EXISTS: _Requirements(target=True),
        ClaimKind.DEFAULT_VALUE: _Requirements(value=True, target=True),
        ClaimKind.RETURN_TYPE: _Requirements(value=True),
        ClaimKind.CONSTANT_VALUE: _Requirements(value=True),
        ClaimKind.USAGE_EXAMPLE: _Requirements(),
        ClaimKind.ROUTE: _Requirements(value=True),
        ClaimKind.CLI_FLAG: _Requirements(value=True),
        ClaimKind.PROSE: _Requirements(),
    }
)


@dataclass(frozen=True, slots=True)
class Claim:
    """One assertion made by documentation about one subject.

    Attributes:
        kind: What is being asserted.
        subject: Normalised dotted reference to the symbol the claim is about.
        location: Where the claim appears, anchored to a real file and line.
        raw_text: The documentation text verbatim. Kept because remediation
            rewrites this exact fragment, and because a finding must be able to
            quote its source.
        asserted_value: Scalar the claim states, as written.
        asserted_signature: Call signature the claim states, when it states one.
        target: Nested element the claim is about, such as a parameter name.
        confidence: Extraction confidence in ``[0, 1]``. This measures how sure
            the extractor is that it read the documentation correctly - never
            how likely the documentation is to be wrong.
    """

    kind: ClaimKind
    subject: str
    location: SourceLocation
    raw_text: str
    asserted_value: str | None = None
    asserted_signature: Signature | None = None
    target: str | None = None
    confidence: float = 1.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "subject", normalize_symbol_reference(self.subject))
        object.__setattr__(self, "raw_text", self.raw_text.strip())

        if not self.subject:
            raise DomainValidationError(
                "Claim subject is not a resolvable symbol reference",
                kind=self.kind.value,
                location=str(self.location),
            )
        if not self.raw_text:
            raise DomainValidationError(
                "Claim must quote the documentation text it came from",
                kind=self.kind.value,
                location=str(self.location),
            )
        if not 0.0 <= self.confidence <= 1.0:
            raise DomainValidationError(
                "Confidence must be between 0 and 1",
                kind=self.kind.value,
                confidence=self.confidence,
            )
        self._validate_required_fields()

    def _validate_required_fields(self) -> None:
        requirements = _REQUIREMENTS[self.kind]
        missing = [
            name
            for name, required, present in (
                ("asserted_value", requirements.value, self.asserted_value is not None),
                ("asserted_signature", requirements.signature, self.asserted_signature is not None),
                ("target", requirements.target, self.target is not None),
            )
            if required and not present
        ]
        if missing:
            raise DomainValidationError(
                "Claim is missing fields required by its kind",
                kind=self.kind.value,
                missing=missing,
                location=str(self.location),
            )

    @property
    def is_deterministic(self) -> bool:
        """Whether this claim can be answered from the symbol table alone.

        Only deterministic claims may produce a ``VERIFIED_BROKEN`` verdict.
        """
        return self.kind is not ClaimKind.PROSE

    @property
    def identity(self) -> tuple[str, str, str, str]:
        """Content identity, excluding line numbers.

        Two occurrences of the same assertion about the same subject in the same
        file are the same claim even after unrelated edits shift them down the
        page. Findings are fingerprinted from this, so a rebased pull request
        does not produce duplicate comments.
        """
        return (
            str(self.location.path),
            self.kind.value,
            self.subject,
            normalize_whitespace(self.raw_text),
        )

    def describe(self) -> str:
        """Return a one-line human description of what is asserted."""
        subject = f"{self.subject}.{self.target}" if self.target else self.subject
        if self.asserted_signature is not None:
            return self.asserted_signature.render(name=self.subject)
        if self.asserted_value is not None:
            return f"{subject} = {self.asserted_value}"
        return subject


@dataclass(frozen=True, slots=True)
class ClaimSet:
    """Every claim extracted from one analysis run, indexed by subject."""

    claims: tuple[Claim, ...] = ()
    _by_subject: Mapping[str, tuple[Claim, ...]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        grouped: dict[str, list[Claim]] = {}
        for claim in self.claims:
            grouped.setdefault(claim.subject, []).append(claim)
        object.__setattr__(
            self,
            "_by_subject",
            MappingProxyType({key: tuple(value) for key, value in grouped.items()}),
        )

    @classmethod
    def build(cls, claims: Sequence[Claim] = ()) -> ClaimSet:
        """Return a claim set ordered by location, for deterministic reports."""
        ordered = tuple(sorted(claims, key=lambda claim: (*claim.location.sort_key, claim.kind)))
        return cls(claims=ordered)

    def for_subject(self, subject: str) -> tuple[Claim, ...]:
        """Return every claim about ``subject``."""
        return self._by_subject.get(normalize_symbol_reference(subject), ())

    def by_kind(self, kind: ClaimKind) -> tuple[Claim, ...]:
        """Return every claim of the given kind."""
        return tuple(claim for claim in self.claims if claim.kind is kind)

    @property
    def subjects(self) -> frozenset[str]:
        """Every subject referenced by at least one claim."""
        return frozenset(self._by_subject)

    @property
    def deterministic(self) -> tuple[Claim, ...]:
        """Claims answerable from the symbol table alone."""
        return tuple(claim for claim in self.claims if claim.is_deterministic)

    def __iter__(self) -> Iterator[Claim]:
        return iter(self.claims)

    def __len__(self) -> int:
        return len(self.claims)
