"""Claims taken from prose, tables and headings.

Prose is where a documentation checker earns its false positives, so every rule
here is anchored on something the author typed deliberately rather than on what
a sentence appears to mean:

* **A default sentence must put both operands in code spans.** "the default
  ``TIMEOUT`` is ``30``" is a claim; "the default timeout is thirty seconds" is
  a sentence, and no rule reads it.
* **A parameter table must sit under a heading that names a symbol in a code
  span.** A table is structure, but the thing it describes is named somewhere
  else, and guessing which nearby word that is invents the subject of every
  claim in the table.
* **A route must name its handler.** ``POST /v1/users`` identifies an endpoint,
  not a symbol, and :class:`~veritas.core.models.Claim` requires a subject that
  resolves. Where no handler is written next to the route, the claim is not
  made - a ``CLAIM_SUBJECT_UNKNOWN`` diagnostic records the gap instead.

A subject inherited from a heading is one inference weaker than the construct
that carried it, and the confidence band says so.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode
from veritas.analysis.docs.calls import is_foreign_reference
from veritas.analysis.docs.claims import ClaimDraft, build
from veritas.analysis.docs.confidence import CERTAIN, MODERATE, weakened
from veritas.analysis.docs.extractors.base import MarkdownExtractor
from veritas.analysis.docs.markdown import Block, BlockKind, TableRow, scan, table_rows
from veritas.analysis.docs.provenance import ExtractedClaim, ExtractionOutput, note
from veritas.analysis.docs.values import normalize_value
from veritas.core.models.claims import ClaimKind
from veritas.core.models.documents import Document
from veritas.core.models.location import SourceLocation
from veritas.shared.text import normalize_symbol_reference

__all__ = ["HTTP_METHODS", "MarkdownProseExtractor"]

#: Methods a documented route may name. The same vocabulary the Python adapter
#: recognises in a decorator, so a documented route and an extracted one are
#: written identically and can be compared as text.
HTTP_METHODS: Final[frozenset[str]] = frozenset(
    {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE"}
)

_ROUTE: Final = re.compile(r"^(?P<method>[A-Za-z]+)\s+(?P<path>/\S*)$")

_SPAN: Final = r"`([^`]+)`"
#: Sentence shapes that state a default. Each requires both the subject and the
#: value to have been written as code, which is the anchor that keeps prose out.
_DEFAULT_SENTENCES: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(
        rf"\bthe\s+default\s+(?:value\s+(?:of|for)\s+)?{_SPAN}\s+is\s+{_SPAN}",
        re.IGNORECASE,
    ),
    re.compile(rf"{_SPAN}\s+defaults?\s+to\s+{_SPAN}", re.IGNORECASE),
    re.compile(rf"{_SPAN}\s+is\s+{_SPAN}\s+by\s+default", re.IGNORECASE),
)

_PARAMETER_HEADERS: Final[frozenset[str]] = frozenset(
    {"parameter", "parameters", "name", "argument", "arg", "option", "field"}
)
_DEFAULT_HEADERS: Final[frozenset[str]] = frozenset({"default", "defaults", "default value"})

_MARKUP: Final = "`* \t"
_MIN_TABLE_ROWS: Final = 2
_MIN_CONSTANT_LENGTH: Final = 2


@dataclass(frozen=True, slots=True)
class _Subject:
    """A symbol named by a heading, and how far its scope reaches."""

    reference: str
    line: int
    level: int


class MarkdownProseExtractor(MarkdownExtractor):
    """Reads the assertions a document's prose and tables make."""

    @property
    def name(self) -> str:
        return "markdown-prose"

    def read(self, document: Document) -> ExtractionOutput:
        """Return every claim the document's prose constructs make."""
        output = ExtractionOutput()
        subject: _Subject | None = None
        for block in scan(document):
            if block.kind is BlockKind.CODE:
                continue
            if block.kind is BlockKind.HEADING:
                subject = _next_subject(block, subject)
                continue
            if block.kind is BlockKind.TABLE:
                output = output.merged(_from_table(document, block, subject))
                continue
            output = output.merged(_from_prose(document, block, subject))
        return output


def _next_subject(block: Block, current: _Subject | None) -> _Subject | None:
    """Return the subject in scope after a heading.

    A heading that names one symbol in a code span sets the subject. A heading
    that names none *clears* it, unless it is nested below the heading that set
    it - ``### Parameters`` under ``## \\`fetch\\`` is still about ``fetch``.
    """
    references = [
        reference
        for span in block.spans()
        if (reference := normalize_symbol_reference(span.text))
        and not is_foreign_reference(reference)
    ]
    if len(references) == 1:
        return _Subject(reference=references[0], line=block.start_line, level=block.level)
    if current is not None and block.level > current.level:
        return current
    return None


def _from_prose(document: Document, block: Block, subject: _Subject | None) -> ExtractionOutput:
    """Return the claims a paragraph or list item makes."""
    output = ExtractionOutput.of(_default_sentences(document, block))
    return output.merged(_routes_in_prose(document, block, subject))


def _default_sentences(document: Document, block: Block) -> tuple[ExtractedClaim | None, ...]:
    """Return the constant claims a block's sentences make."""
    claims: list[ExtractedClaim | None] = []
    for number, line in block.numbered():
        for pattern in _DEFAULT_SENTENCES:
            for found in pattern.finditer(line):
                claims.append(_constant_claim(document, found, number))
    return tuple(claims)


def _constant_claim(
    document: Document, found: re.Match[str], line: int
) -> ExtractedClaim | None:
    """Return the claim one matched default sentence makes."""
    reference = normalize_symbol_reference(found.group(1))
    value = normalize_value(found.group(2))
    if not reference or value is None:
        return None
    if is_foreign_reference(reference) or not _is_constant_like(reference):
        return None
    return build(
        ClaimDraft(
            kind=ClaimKind.CONSTANT_VALUE,
            subject=reference,
            location=document.locate(line),
            raw_text=found.group(0),
            asserted_value=value,
        ),
        rule="markdown.prose-default",
        confidence=MODERATE,
        evidence=(note("construct", "prose_sentence"), note("operands", "code_spans")),
    )


def _is_constant_like(reference: str) -> bool:
    """Whether a reference is spelled the way a constant or an attribute is.

    A bare lowercase word in backticks is far more often a parameter, a flag or
    a noun than a module-level constant. Requiring a dot or an upper-case name
    is what keeps "the default ``timeout`` is ``30``" from becoming a claim
    about a symbol called ``timeout`` that never existed.
    """
    if "." in reference:
        return True
    return reference.isupper() and len(reference) >= _MIN_CONSTANT_LENGTH


def _routes_in_prose(
    document: Document, block: Block, subject: _Subject | None
) -> ExtractionOutput:
    """Return the route claims a block's code spans make."""
    spans = block.spans()
    routes = [(span, route) for span in spans if (route := _route_value(span.text)) is not None]
    if not routes:
        return ExtractionOutput()
    handlers = [
        reference
        for span in spans
        if _route_value(span.text) is None
        and (reference := normalize_symbol_reference(span.text))
        and not is_foreign_reference(reference)
    ]
    claims: list[ExtractedClaim | None] = []
    diagnostics: list[Diagnostic] = []
    for span, route in routes:
        location = document.locate(span.line)
        handler = _sole_handler(handlers, subject)
        if handler is None:
            diagnostics.append(_unknown_subject(location, route))
            continue
        claims.append(_route_claim(location, route, handler, span.text))
    return ExtractionOutput.of(claims, diagnostics)


def _from_table(document: Document, block: Block, subject: _Subject | None) -> ExtractionOutput:
    """Return the claims a pipe table makes."""
    rows = table_rows(block)
    if len(rows) < _MIN_TABLE_ROWS:
        return ExtractionOutput()
    columns = _columns(rows[0])
    if "parameter" not in columns:
        return _routes_in_table(document, rows)
    if subject is None:
        return ExtractionOutput(
            diagnostics=(
                Diagnostic(
                    code=DiagnosticCode.CLAIM_SUBJECT_UNKNOWN,
                    message=(
                        "A parameter table names no symbol it describes, and no heading "
                        "above it names one in a code span; its rows were not claimed"
                    ),
                    location=document.locate(block.start_line, block.end_line),
                ),
            )
        )
    claims: list[ExtractedClaim | None] = []
    for row in rows[1:]:
        claims.extend(_table_row_claims(document, row, columns, subject))
    return ExtractionOutput.of(claims)


def _table_row_claims(
    document: Document, row: TableRow, columns: dict[str, int], subject: _Subject
) -> tuple[ExtractedClaim | None, ...]:
    """Return the claims one parameter-table row makes."""
    name = _identifier(_cell(row, columns["parameter"]))
    if name is None:
        return ()
    location = document.locate(row.line)
    evidence = (
        note("construct", "parameter_table"),
        note("subject", f"heading:{subject.line}"),
    )
    claims: list[ExtractedClaim | None] = [
        build(
            ClaimDraft(
                kind=ClaimKind.PARAMETER_EXISTS,
                subject=subject.reference,
                location=location,
                raw_text=" | ".join(row.cells),
                target=name,
            ),
            rule="markdown.parameter-table",
            confidence=weakened(CERTAIN),
            evidence=evidence,
        )
    ]
    default = normalize_value(_cell(row, columns.get("default", -1)))
    if default is not None:
        claims.append(
            build(
                ClaimDraft(
                    kind=ClaimKind.DEFAULT_VALUE,
                    subject=subject.reference,
                    location=location,
                    raw_text=" | ".join(row.cells),
                    asserted_value=default,
                    target=name,
                ),
                rule="markdown.parameter-table-default",
                confidence=weakened(CERTAIN),
                evidence=evidence,
            )
        )
    return tuple(claims)


def _routes_in_table(document: Document, rows: tuple[TableRow, ...]) -> ExtractionOutput:
    """Return the route claims a table's rows make.

    A row states a route when one cell spells ``METHOD /path`` and exactly one
    other cell spells a symbol reference. Two candidate handlers in a row is an
    ambiguity, and an ambiguity is never resolved by position.
    """
    claims: list[ExtractedClaim | None] = []
    diagnostics: list[Diagnostic] = []
    for row in rows[1:]:
        routes = [route for cell in row.cells if (route := _route_value(cell)) is not None]
        if not routes:
            continue
        handlers = [
            reference
            for cell in row.cells
            if _route_value(cell) is None
            and (reference := normalize_symbol_reference(cell))
            and not is_foreign_reference(reference)
        ]
        location = document.locate(row.line)
        for route in routes:
            handler = _sole_handler(handlers, None)
            if handler is None:
                diagnostics.append(_unknown_subject(location, route))
                continue
            claims.append(_route_claim(location, route, handler, " | ".join(row.cells)))
    return ExtractionOutput.of(claims, diagnostics)


def _route_claim(
    location: SourceLocation, route: str, handler: str, raw_text: str
) -> ExtractedClaim | None:
    """Return the claim one documented route makes."""
    return build(
        ClaimDraft(
            kind=ClaimKind.ROUTE,
            subject=handler,
            location=location,
            raw_text=raw_text,
            asserted_value=route,
        ),
        rule="markdown.route-literal",
        confidence=weakened(CERTAIN),
        evidence=(note("construct", "route_literal"), note("subject", "named_handler")),
    )


def _unknown_subject(location: SourceLocation, route: str) -> Diagnostic:
    """Return the diagnostic for a route whose handler is not written down."""
    return Diagnostic(
        code=DiagnosticCode.CLAIM_SUBJECT_UNKNOWN,
        message=(
            f"The documented route {route} names no handler, and a claim needs a symbol "
            f"to be about; it was recorded here rather than guessed at"
        ),
        location=location,
        subject=route,
    )


def _sole_handler(handlers: list[str], subject: _Subject | None) -> str | None:
    """Return the one symbol a route can be attributed to, or ``None``."""
    if len(handlers) == 1:
        return handlers[0]
    return subject.reference if not handlers and subject is not None else None


def _route_value(text: str) -> str | None:
    """Return ``METHOD /path`` as the symbol table spells it, or ``None``."""
    matched = _ROUTE.match(text.strip().strip(_MARKUP))
    if matched is None:
        return None
    method = matched["method"].upper()
    return f"{method} {matched['path']}" if method in HTTP_METHODS else None


def _columns(header: TableRow) -> dict[str, int]:
    """Return the indexes of the columns this layer knows how to read."""
    found: dict[str, int] = {}
    for index, cell in enumerate(header.cells):
        title = cell.strip().strip(_MARKUP).lower()
        if title in _PARAMETER_HEADERS:
            found.setdefault("parameter", index)
        elif title in _DEFAULT_HEADERS:
            found.setdefault("default", index)
    return found


def _cell(row: TableRow, index: int) -> str:
    """Return one cell's text, or the empty string when the row is short."""
    return row.cells[index] if 0 <= index < len(row.cells) else ""


def _identifier(cell: str) -> str | None:
    """Return the parameter name a cell spells, or ``None``."""
    candidate = cell.strip().strip(_MARKUP).lstrip("*")
    return candidate if candidate.isidentifier() else None
