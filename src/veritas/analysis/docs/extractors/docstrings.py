"""Claims taken from a docstring, about the symbol it is attached to.

This is the highest-precision extractor in the layer, for one structural reason:
it never has to work out what the documentation is about. A Markdown paragraph
names its subject in prose and the extractor has to recognise the name; a
docstring hangs off a declaration, and the collector has already paired the two
by exact span. Everything here is therefore a claim about a subject that is
known, not inferred.

It is not a :class:`~veritas.core.ports.ClaimExtractor`. That port takes a
document and nothing else, which is the right contract for a documentation
*file* - and exactly one field short of what a docstring needs. Widening the
port so one implementation can carry a symbol would put a field on every future
extractor that only this one uses; taking the pair explicitly here does not.
"""

from __future__ import annotations

from dataclasses import dataclass

from veritas.analysis.docs.calls import read_snippet
from veritas.analysis.docs.claims import ClaimDraft, build
from veritas.analysis.docs.collector import DocumentBinding
from veritas.analysis.docs.confidence import CERTAIN
from veritas.analysis.docs.extractors.code import claims_from_python
from veritas.analysis.docs.provenance import ExtractedClaim, ExtractionOutput, note
from veritas.analysis.docs.sections import (
    DocumentedField,
    DocumentedReturn,
    Section,
    SectionKind,
    dedent_lines,
    documented_default,
    parameter_fields,
    return_type,
    sphinx_fields,
    split_sections,
)
from veritas.core.models.claims import ClaimKind
from veritas.core.models.documents import Document, DocumentKind
from veritas.core.models.symbols import Symbol

__all__ = ["DocstringExtractor"]

_ORIGIN = "docstring"


@dataclass(frozen=True, slots=True)
class DocstringExtractor:
    """Reads what a docstring asserts about its own declaration."""

    @property
    def name(self) -> str:
        """Stable identifier used in logs and coverage statistics."""
        return _ORIGIN

    def supports(self, binding: DocumentBinding) -> bool:
        """Return whether this extractor can read ``binding``.

        A docstring with no symbol is not readable here. The collector has
        already recorded why the pairing failed, so returning quietly is not a
        silent gap.
        """
        return binding.document.kind is DocumentKind.DOCSTRING and binding.symbol is not None

    def read(self, binding: DocumentBinding) -> ExtractionOutput:
        """Return every claim the docstring makes, each with its evidence."""
        if not self.supports(binding) or binding.symbol is None:
            return ExtractionOutput()
        document = binding.document
        symbol = binding.symbol

        output = ExtractionOutput.of(_signature_line(document, symbol))
        for section in split_sections(document):
            output = output.merged(_from_section(document, symbol, section))
        return output.merged(ExtractionOutput.of(_from_sphinx(document, symbol)))


def _from_section(document: Document, symbol: Symbol, section: Section) -> ExtractionOutput:
    """Return the claims one docstring section makes."""
    if section.kind is SectionKind.PARAMETERS:
        return ExtractionOutput.of(
            claim
            for documented in parameter_fields(section)
            for claim in _field_claims(document, symbol, documented, section.style.value)
        )
    if section.kind is SectionKind.RETURNS:
        return ExtractionOutput.of((_return_claim(document, symbol, return_type(section)),))
    if section.kind is SectionKind.EXAMPLES:
        return claims_from_python(
            document,
            "\n".join(dedent_lines(section.lines)),
            first_line=section.first_line,
            origin=_ORIGIN,
        )
    return ExtractionOutput()


def _from_sphinx(document: Document, symbol: Symbol) -> tuple[ExtractedClaim | None, ...]:
    """Return the claims a Sphinx field list makes."""
    fields = sphinx_fields(document)
    claims: list[ExtractedClaim | None] = [
        claim
        for documented in fields.parameters
        for claim in _field_claims(document, symbol, documented, "sphinx")
    ]
    claims.append(_return_claim(document, symbol, fields.returns))
    return tuple(claims)


def _field_claims(
    document: Document, symbol: Symbol, documented: DocumentedField, style: str
) -> tuple[ExtractedClaim | None, ...]:
    """Return the claims one documented parameter makes."""
    raw_text = _line_text(document, documented.line)
    evidence = (note("construct", f"{style}_parameter"), note("subject", "attached_symbol"))
    claims: list[ExtractedClaim | None] = [
        build(
            ClaimDraft(
                kind=ClaimKind.PARAMETER_EXISTS,
                subject=symbol.qualified_name,
                location=document.locate(documented.line),
                raw_text=raw_text,
                target=documented.name,
            ),
            rule=f"{_ORIGIN}.{style}-parameter",
            confidence=CERTAIN,
            evidence=evidence,
        )
    ]
    default = documented_default(documented.description)
    if default is not None:
        claims.append(
            build(
                ClaimDraft(
                    kind=ClaimKind.DEFAULT_VALUE,
                    subject=symbol.qualified_name,
                    location=document.locate(documented.line),
                    raw_text=raw_text,
                    asserted_value=default,
                    target=documented.name,
                ),
                rule=f"{_ORIGIN}.{style}-default",
                confidence=CERTAIN,
                evidence=(*evidence, note("marker", "default")),
            )
        )
    return tuple(claims)


def _return_claim(
    document: Document, symbol: Symbol, documented: DocumentedReturn | None
) -> ExtractedClaim | None:
    """Return the claim a documented return type makes."""
    if documented is None:
        return None
    return build(
        ClaimDraft(
            kind=ClaimKind.RETURN_TYPE,
            subject=symbol.qualified_name,
            location=document.locate(documented.line),
            raw_text=_line_text(document, documented.line),
            asserted_value=documented.type_text,
        ),
        rule=f"{_ORIGIN}.return-type",
        confidence=CERTAIN,
        evidence=(note("construct", "returns_section"), note("subject", "attached_symbol")),
    )


def _signature_line(document: Document, symbol: Symbol) -> tuple[ExtractedClaim | None, ...]:
    """Return the claim an opening signature line makes.

    Only when the line calls the symbol the docstring belongs to. A docstring
    that opens by calling something else is showing an example, and the example
    rules read it where it sits.
    """
    opening = next((line for line in document.lines if line.strip()), None)
    if opening is None:
        return ()
    snippet = read_snippet(opening.strip())
    if snippet is None:
        return ()
    calls = snippet.calls()
    if len(calls) != 1:
        return ()
    call = calls[0]
    if call.signature is None or call.callee.rpartition(".")[2] != symbol.name:
        return ()
    line = document.lines.index(opening) + 1
    return (
        build(
            ClaimDraft(
                kind=ClaimKind.SIGNATURE,
                subject=symbol.qualified_name,
                location=document.locate(line),
                raw_text=opening.strip(),
                asserted_signature=call.signature,
            ),
            rule=f"{_ORIGIN}.signature-line",
            confidence=CERTAIN,
            evidence=(note("construct", "opening_line"), note("subject", "attached_symbol")),
        ),
    )


def _line_text(document: Document, line: int) -> str:
    """Return one document line, or the empty string if it is out of range."""
    if 1 <= line <= len(document.lines):
        return document.lines[line - 1].strip()
    return ""
