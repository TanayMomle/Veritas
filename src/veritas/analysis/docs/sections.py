"""Splitting a docstring into the sections that assert something.

Three conventions are in wide use and all three are read here: Google
(``Args:`` followed by an indented block), NumPy (``Parameters`` underlined with
dashes) and Sphinx field lists (``:param x:``). No format is guessed at - a
docstring may use all three at once and each is recognised by its own shape.

Section *structure* is lexical: a line ends with a colon, or the next line is a
row of dashes. Regular expressions are the right tool for that and are used for
it. Anything that is program structure - a default value, a return type - is
handed to :mod:`ast` through :mod:`veritas.analysis.docs.values`, never matched
by a pattern.

Only a fixed vocabulary of section titles is recognised. A general "any word
followed by a colon opens a section" rule turns every sentence ending in a colon
into a parameter block, and the fields extracted from one are exactly the fields
nobody wrote.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from veritas.analysis.docs.values import normalize_value, parse_type_expression
from veritas.core.models.documents import Document

__all__ = [
    "DocumentedField",
    "DocumentedReturn",
    "Section",
    "SectionKind",
    "SectionStyle",
    "SphinxFields",
    "dedent_lines",
    "documented_default",
    "parameter_fields",
    "return_type",
    "sphinx_fields",
    "split_sections",
]

_MIN_UNDERLINE = 3


class SectionKind(StrEnum):
    """What a docstring section is about."""

    PARAMETERS = "parameters"
    RETURNS = "returns"
    EXAMPLES = "examples"
    #: Recognised as a section - so it terminates the one before it - but read
    #: for nothing. ``Raises:`` and ``Notes:`` are prose about behaviour.
    OTHER = "other"


class SectionStyle(StrEnum):
    """Which convention declared the section."""

    GOOGLE = "google"
    NUMPY = "numpy"


_TITLES: Final[Mapping[str, SectionKind]] = MappingProxyType(
    {
        "args": SectionKind.PARAMETERS,
        "arguments": SectionKind.PARAMETERS,
        "parameters": SectionKind.PARAMETERS,
        "keyword args": SectionKind.PARAMETERS,
        "keyword arguments": SectionKind.PARAMETERS,
        "other parameters": SectionKind.PARAMETERS,
        "returns": SectionKind.RETURNS,
        "yields": SectionKind.RETURNS,
        "example": SectionKind.EXAMPLES,
        "examples": SectionKind.EXAMPLES,
        "attributes": SectionKind.OTHER,
        "raises": SectionKind.OTHER,
        "note": SectionKind.OTHER,
        "notes": SectionKind.OTHER,
        "references": SectionKind.OTHER,
        "see also": SectionKind.OTHER,
        "todo": SectionKind.OTHER,
        "warning": SectionKind.OTHER,
        "warnings": SectionKind.OTHER,
        "warns": SectionKind.OTHER,
    }
)

_GOOGLE_HEADER: Final = re.compile(r"^(?P<indent>\s*)(?P<title>[A-Za-z][A-Za-z ]*):\s*$")
_GOOGLE_FIELD: Final = re.compile(
    r"^(?P<name>\*{0,2}[A-Za-z_]\w*)\s*(?:\((?P<type>[^)]*)\))?\s*:\s?(?P<description>.*)$"
)
_NUMPY_FIELD: Final = re.compile(
    r"^(?P<names>[A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*(?::\s*(?P<type>.*))?$"
)
_SPHINX_PARAM: Final = re.compile(
    r"^\s*:param\s+(?:(?P<type>[^:]+?)\s+)?(?P<name>\*{0,2}[A-Za-z_]\w*)\s*:\s?"
    r"(?P<description>.*)$"
)
_SPHINX_TYPE: Final = re.compile(r"^\s*:type\s+(?P<name>\*{0,2}[A-Za-z_]\w*)\s*:\s?(?P<type>.*)$")
_SPHINX_RTYPE: Final = re.compile(r"^\s*:rtype:\s?(?P<type>.*)$")

#: How a default is written inside a description. Each pattern anchors on a
#: literal marker; the captured text is then required to *parse* as a value, so
#: "defaults to whatever the server said" captures and is then rejected.
_DEFAULT_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r"\(\s*default(?:s\s+to|\s*[:=])?\s*(?P<value>[^)]+?)\s*\)", re.IGNORECASE),
    re.compile(r"\bdefaults?\s+to\s+(?P<value>[^.;,]+)", re.IGNORECASE),
    re.compile(r",\s*default(?:s\s+to)?\s*[:=]?\s*(?P<value>[^.;,]+)", re.IGNORECASE),
)


@dataclass(frozen=True, slots=True)
class Section:
    """One docstring section and where its body lives.

    Attributes:
        kind: What the section is about.
        style: Which convention declared it.
        title: The title as written.
        lines: Body lines, blank ones included so offsets stay true.
        first_line: Document-relative line number of ``lines[0]``.
        header_line: Document-relative line number of the title.
    """

    kind: SectionKind
    style: SectionStyle
    title: str
    lines: tuple[str, ...]
    first_line: int
    header_line: int

    def numbered(self) -> tuple[tuple[int, str], ...]:
        """Return ``(document line number, text)`` for each body line."""
        return tuple(
            (self.first_line + offset, line) for offset, line in enumerate(self.lines)
        )


@dataclass(frozen=True, slots=True)
class DocumentedField:
    """One documented parameter.

    Attributes:
        name: Parameter name, with any ``*`` prefix removed so it matches the
            name a signature records.
        type_text: Documented type, as written, or ``None``.
        description: Everything after the colon, continuation lines joined.
        line: Document-relative line the field starts on.
    """

    name: str
    type_text: str | None
    description: str
    line: int


@dataclass(frozen=True, slots=True)
class DocumentedReturn:
    """A documented return type and the line that stated it."""

    type_text: str
    line: int


@dataclass(frozen=True, slots=True)
class SphinxFields:
    """Everything a Sphinx field list asserted."""

    parameters: tuple[DocumentedField, ...] = ()
    returns: DocumentedReturn | None = None


def split_sections(document: Document) -> tuple[Section, ...]:
    """Return the sections ``document`` declares, in order."""
    lines = document.lines
    headers = _headers(lines)
    sections: list[Section] = []
    for position, header in enumerate(headers):
        limit = headers[position + 1].index if position + 1 < len(headers) else len(lines)
        body_start, body = _body(lines, header, limit)
        sections.append(
            Section(
                kind=header.kind,
                style=header.style,
                title=header.title,
                lines=body,
                first_line=body_start + 1,
                header_line=header.index + 1,
            )
        )
    return tuple(sections)


def parameter_fields(section: Section) -> tuple[DocumentedField, ...]:
    """Return the parameters ``section`` documents.

    Empty for any section that is not a parameter block, so a caller never has
    to remember which kinds carry fields.
    """
    if section.kind is not SectionKind.PARAMETERS:
        return ()
    if section.style is SectionStyle.GOOGLE:
        return _google_fields(section)
    return _numpy_fields(section)


def return_type(section: Section) -> DocumentedReturn | None:
    """Return the type ``section`` documents as its result, or ``None``.

    Google writes ``int: the number of rows``; NumPy writes the type on its own
    line. Both are only read when what they name parses as a type expression - a
    ``Returns:`` block that opens with a sentence documents behaviour, not a
    type.
    """
    if section.kind is not SectionKind.RETURNS:
        return None
    for number, line in section.numbered():
        if not line.strip():
            continue
        candidate = _return_candidate(line, section.style)
        parsed = None if candidate is None else parse_type_expression(candidate)
        return None if parsed is None else DocumentedReturn(type_text=parsed, line=number)
    return None


def sphinx_fields(document: Document) -> SphinxFields:
    """Return everything the document's Sphinx field list asserts.

    Read from the whole document rather than from a section: a field list has no
    header, and the fields may be interleaved with prose.
    """
    parameters: dict[str, DocumentedField] = {}
    types: dict[str, str] = {}
    returns: DocumentedReturn | None = None

    for offset, line in enumerate(document.lines):
        number = offset + 1
        parameter = _SPHINX_PARAM.match(line)
        if parameter is not None:
            name = parameter["name"].lstrip("*")
            parameters.setdefault(
                name,
                DocumentedField(
                    name=name,
                    type_text=_clean_type(parameter["type"]),
                    description=parameter["description"].strip(),
                    line=number,
                ),
            )
            continue
        declared = _SPHINX_TYPE.match(line)
        if declared is not None:
            types.setdefault(declared["name"].lstrip("*"), declared["type"].strip())
            continue
        result = _SPHINX_RTYPE.match(line)
        if result is not None and returns is None:
            parsed = parse_type_expression(result["type"])
            if parsed is not None:
                returns = DocumentedReturn(type_text=parsed, line=number)

    return SphinxFields(
        parameters=tuple(
            field if field.type_text is not None else _with_type(field, types.get(field.name))
            for field in parameters.values()
        ),
        returns=returns,
    )


def documented_default(description: str) -> str | None:
    """Return the default value ``description`` states, or ``None``.

    The marker is matched lexically; the value it captures must then parse as a
    value. "Defaults to the value of the environment variable" matches the
    marker and is rejected on the value, which is the intended order: recognise
    liberally, claim conservatively.
    """
    for pattern in _DEFAULT_PATTERNS:
        found = pattern.search(description)
        if found is None:
            continue
        value = normalize_value(found["value"])
        if value is not None:
            return value
    return None


def dedent_lines(lines: Sequence[str], *, skip_first: bool = False) -> tuple[str, ...]:
    """Remove the shared indentation from ``lines``, one line for one line.

    :func:`textwrap.dedent` is not used, and the reason is not stylistic: it
    joins, normalises and re-splits, which silently drops a trailing
    whitespace-only line. Every line number in this layer is an offset into a
    file, so a transformation that can lose a line can move every claim below it.

    Args:
        lines: The block to dedent.
        skip_first: Leave the first line alone and exclude it from the
            calculation. A docstring's opening line follows the quote and has no
            indentation of its own.
    """
    body = lines[1:] if skip_first else lines
    indents = [len(line) - len(line.lstrip()) for line in body if line.strip()]
    margin = min(indents) if indents else 0
    dedented = tuple("" if not line.strip() else line[margin:] for line in body)
    return (lines[0], *dedented) if skip_first and lines else dedented


@dataclass(frozen=True, slots=True)
class _Header:
    """A recognised section title."""

    index: int
    kind: SectionKind
    style: SectionStyle
    title: str
    indent: int
    body_start: int


def _headers(lines: Sequence[str]) -> tuple[_Header, ...]:
    """Return every section header in the document, in order."""
    found: list[_Header] = []
    for index, line in enumerate(lines):
        header = _numpy_header(lines, index) or _google_header(line, index)
        if header is not None:
            found.append(header)
    return tuple(found)


def _google_header(line: str, index: int) -> _Header | None:
    """Return the Google-style header ``line`` declares, or ``None``."""
    matched = _GOOGLE_HEADER.match(line)
    if matched is None:
        return None
    kind = _TITLES.get(matched["title"].strip().lower())
    if kind is None:
        return None
    return _Header(
        index=index,
        kind=kind,
        style=SectionStyle.GOOGLE,
        title=matched["title"].strip(),
        indent=len(matched["indent"]),
        body_start=index + 1,
    )


def _numpy_header(lines: Sequence[str], index: int) -> _Header | None:
    """Return the NumPy-style header at ``index``, or ``None``."""
    title = lines[index].strip()
    kind = _TITLES.get(title.lower())
    if kind is None or index + 1 >= len(lines) or not _is_underline(lines[index + 1]):
        return None
    return _Header(
        index=index,
        kind=kind,
        style=SectionStyle.NUMPY,
        title=title,
        indent=len(lines[index]) - len(lines[index].lstrip()),
        body_start=index + 2,
    )


def _is_underline(line: str) -> bool:
    """Whether ``line`` is a NumPy section underline."""
    stripped = line.strip()
    return len(stripped) >= _MIN_UNDERLINE and set(stripped) == {"-"}


def _body(lines: Sequence[str], header: _Header, limit: int) -> tuple[int, tuple[str, ...]]:
    """Return the body of one section as ``(first index, lines)``.

    A Google section ends where indentation returns to the header's level, which
    is what stops a trailing paragraph from being read as more parameters.
    """
    end = limit
    if header.style is SectionStyle.GOOGLE:
        for index in range(header.body_start, limit):
            stripped = lines[index].strip()
            if stripped and len(lines[index]) - len(lines[index].lstrip()) <= header.indent:
                end = index
                break
    body = list(lines[header.body_start : end])
    while body and not body[-1].strip():
        body.pop()
    return (header.body_start, tuple(body))


def _base_indent(lines: Sequence[str]) -> int:
    """Return the indentation shared by a section body's outermost lines."""
    indents = [len(line) - len(line.lstrip()) for line in lines if line.strip()]
    return min(indents) if indents else 0


def _google_fields(section: Section) -> tuple[DocumentedField, ...]:
    """Return the fields of a Google-style parameter block."""
    base = _base_indent(section.lines)
    fields: list[DocumentedField] = []
    continuation: list[str] = []
    for number, line in section.numbered():
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if indent > base and fields:
            continuation.append(line.strip())
            continue
        matched = _GOOGLE_FIELD.match(line.strip()) if indent == base else None
        if matched is None:
            continue
        fields = _flush(fields, continuation)
        continuation = []
        fields.append(
            DocumentedField(
                name=matched["name"].lstrip("*"),
                type_text=_clean_type(matched["type"]),
                description=matched["description"].strip(),
                line=number,
            )
        )
    return tuple(_flush(fields, continuation))


def _numpy_fields(section: Section) -> tuple[DocumentedField, ...]:
    """Return the fields of a NumPy-style parameter block."""
    base = _base_indent(section.lines)
    fields: list[DocumentedField] = []
    continuation: list[str] = []
    for number, line in section.numbered():
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if indent > base and fields:
            continuation.append(line.strip())
            continue
        matched = _NUMPY_FIELD.match(line.strip()) if indent == base else None
        if matched is None:
            continue
        fields = _flush(fields, continuation)
        continuation = []
        type_text = _clean_type(matched["type"])
        fields.extend(
            DocumentedField(
                name=name.strip(),
                type_text=type_text,
                description="",
                line=number,
            )
            for name in matched["names"].split(",")
        )
    return tuple(_documented(_flush(fields, continuation)))


def _documented(fields: Sequence[DocumentedField]) -> list[DocumentedField]:
    """Drop NumPy fields that state neither a type nor a description.

    A bare word at the section's own indentation matches the field grammar, so a
    stray ``TODO`` left inside a ``Parameters`` block would otherwise become a
    documented parameter. A parameter documented with nothing at all is not
    documented.
    """
    return [field for field in fields if field.type_text or field.description]


def _flush(fields: list[DocumentedField], continuation: Sequence[str]) -> list[DocumentedField]:
    """Attach buffered continuation lines to the fields they describe."""
    if not fields or not continuation:
        return fields
    extra = " ".join(continuation)
    # NumPy declares several names on one line; the description below belongs to
    # all of them, so every field sharing the last line is extended.
    last_line = fields[-1].line
    return [
        DocumentedField(
            name=field.name,
            type_text=field.type_text,
            description=f"{field.description} {extra}".strip(),
            line=field.line,
        )
        if field.line == last_line
        else field
        for field in fields
    ]


def _return_candidate(line: str, style: SectionStyle) -> str | None:
    """Return the text a ``Returns`` line offers as a type, or ``None``."""
    stripped = line.strip()
    if style is SectionStyle.GOOGLE:
        head, separator, _ = stripped.partition(":")
        return head if separator else None
    head, separator, tail = stripped.partition(" : ")
    return tail if separator else head


def _clean_type(text: str | None) -> str | None:
    """Return a documented type with its ``optional`` qualifier removed."""
    if text is None:
        return None
    head = text.split(",")[0].strip()
    return head or None


def _with_type(field: DocumentedField, type_text: str | None) -> DocumentedField:
    """Return ``field`` carrying a type declared by a separate ``:type:`` line."""
    return DocumentedField(
        name=field.name,
        type_text=type_text,
        description=field.description,
        line=field.line,
    )
