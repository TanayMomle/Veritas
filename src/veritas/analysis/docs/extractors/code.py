"""Claims taken from code written inside documentation.

Three constructs carry code, and all three are read the same way so that a
README example and a docstring example cannot disagree about what they assert:

* a fenced block whose info string names Python;
* a doctest session, whose prompts are stripped first;
* an inline ``code`` span, when what it spells is a call or a dotted name.

An inline span is where precision is won or lost. Backticks are used for
anything a writer wants in a monospaced font - ``true``, ``--verbose``, a word
being used carefully - so a bare word in backticks claims nothing here. Only a
span that is *dotted* or *called* is read as a symbol reference, because those
are the two shapes prose does not produce by accident.

Everything that fails to parse becomes a diagnostic. An example nobody can
compile is a coverage gap, and under ADR 0004 a gap is said out loud rather than
skipped.
"""

from __future__ import annotations

from typing import Final

from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode
from veritas.analysis.docs.calls import (
    DocumentedCall,
    Snippet,
    is_foreign_reference,
    read_snippet,
)
from veritas.analysis.docs.claims import ClaimDraft, build
from veritas.analysis.docs.confidence import CERTAIN, STRONG
from veritas.analysis.docs.extractors.base import MarkdownExtractor
from veritas.analysis.docs.markdown import Block, BlockKind, CodeSpan, scan
from veritas.analysis.docs.provenance import ExtractedClaim, ExtractionOutput, note
from veritas.core.models.claims import ClaimKind
from veritas.core.models.documents import Document

__all__ = ["MarkdownCodeExtractor", "claims_from_python", "claims_from_span"]

_FENCED: Final = "fenced_code[python]"
_INLINE: Final = "inline_code"

#: Suffixes that make a dotted span a filename rather than a symbol. Every
#: README writes ``README.md`` and ``pyproject.toml`` in backticks, and both
#: parse as perfectly good dotted references - which is precisely the shape this
#: extractor otherwise treats as a symbol. Matching the suffix is a lexical
#: judgement, and it is the cheapest place to make it.
_FILE_SUFFIXES: Final[frozenset[str]] = frozenset(
    {
        "cfg",
        "csv",
        "css",
        "env",
        "html",
        "ini",
        "js",
        "json",
        "lock",
        "md",
        "py",
        "rst",
        "sh",
        "toml",
        "ts",
        "txt",
        "xml",
        "yaml",
        "yml",
    }
)


class MarkdownCodeExtractor(MarkdownExtractor):
    """Reads the code a Markdown document contains."""

    @property
    def name(self) -> str:
        return "markdown-code"

    def read(self, document: Document) -> ExtractionOutput:
        """Return every claim the document's code constructs make."""
        output = ExtractionOutput()
        for block in scan(document):
            output = output.merged(_from_block(document, block))
        return output


def claims_from_python(
    document: Document, source: str, *, first_line: int, origin: str
) -> ExtractionOutput:
    """Return the claims a Python snippet makes.

    Args:
        document: The document the snippet was found in.
        source: The snippet text, without any fence.
        first_line: Document-relative line ``source`` starts on.
        origin: Rule-name prefix, naming where the snippet came from.
    """
    snippet = read_snippet(source)
    if snippet is None:
        return ExtractionOutput(
            diagnostics=(
                Diagnostic(
                    code=DiagnosticCode.EXAMPLE_UNPARSEABLE,
                    message=(
                        "A documented Python example is not valid Python; "
                        "no claim was taken from it"
                    ),
                    location=document.locate(first_line, first_line + _line_span(source)),
                ),
            )
        )
    return ExtractionOutput.of(_snippet_claims(document, snippet, first_line, origin))


def claims_from_span(document: Document, span: CodeSpan, *, origin: str) -> ExtractionOutput:
    """Return the claims one inline code span makes.

    A span that spells a call with arguments documents an interface or a use of
    one; a span that spells ``close()`` or ``Client.fetch`` names a symbol; a
    span that spells anything else is left alone.
    """
    reference = span.text.strip()
    call = _sole_call(read_snippet(reference))
    if call is not None:
        if _is_empty_call(call, reference):
            return _named_symbol(document, span, call.callee, shape="empty_call", origin=origin)
        return ExtractionOutput.of(_call_claims(document, call, span.line, origin, _INLINE))
    if "." not in reference or _is_filename(reference):
        return ExtractionOutput()
    return _named_symbol(document, span, reference, shape="dotted_name", origin=origin)


def _from_block(document: Document, block: Block) -> ExtractionOutput:
    """Return the claims one Markdown block's code makes."""
    if block.kind is BlockKind.CODE:
        if not block.is_python:
            return ExtractionOutput()
        return claims_from_python(
            document, block.text, first_line=block.content_start_line, origin="markdown"
        )
    output = ExtractionOutput()
    for span in block.spans():
        output = output.merged(claims_from_span(document, span, origin="markdown"))
    return output


def _snippet_claims(
    document: Document, snippet: Snippet, first_line: int, origin: str
) -> tuple[ExtractedClaim | None, ...]:
    """Return every claim a parsed snippet makes."""
    claims: list[ExtractedClaim | None] = [
        build(
            ClaimDraft(
                kind=ClaimKind.SYMBOL_EXISTS,
                subject=imported.name,
                location=document.locate(first_line + imported.line - 1),
                raw_text=imported.text,
            ),
            rule=f"{origin}.fenced-import",
            confidence=CERTAIN,
            evidence=(note("construct", _FENCED), note("subject", "import_target")),
        )
        for imported in snippet.imports()
    ]
    for call in snippet.calls():
        claims.extend(
            _call_claims(document, call, first_line + call.start_line - 1, origin, _FENCED)
        )
    return tuple(claims)


def _call_claims(
    document: Document, call: DocumentedCall, line: int, origin: str, construct: str
) -> tuple[ExtractedClaim | None, ...]:
    """Return the claims one documented call makes.

    An interface-shaped call yields exactly one signature claim. Emitting
    parameter claims beside it would report the same mismatch twice, on the same
    line, from two rules - which is how a tool teaches reviewers to skim.
    """
    end = line + (call.end_line - call.start_line)
    location = document.locate(line, end)
    if call.signature is not None:
        return (
            build(
                ClaimDraft(
                    kind=ClaimKind.SIGNATURE,
                    subject=call.callee,
                    location=location,
                    raw_text=call.text,
                    asserted_signature=call.signature,
                ),
                rule=f"{origin}.interface-call",
                confidence=CERTAIN,
                evidence=(note("construct", construct), note("shape", "interface")),
            ),
        )

    claims: list[ExtractedClaim | None] = [
        build(
            ClaimDraft(
                kind=ClaimKind.USAGE_EXAMPLE,
                subject=call.callee,
                location=location,
                raw_text=call.text,
            ),
            rule=f"{origin}.usage-call",
            confidence=CERTAIN,
            evidence=(note("construct", construct), note("shape", "usage")),
        )
    ]
    claims.extend(
        build(
            ClaimDraft(
                kind=ClaimKind.PARAMETER_EXISTS,
                subject=call.callee,
                # The fragment, not the enclosing call: two keywords in one call
                # are two assertions, and a claim's identity is its quoted text.
                location=document.locate(line + keyword.line - call.start_line),
                raw_text=keyword.text,
                target=keyword.name,
            ),
            rule=f"{origin}.usage-keyword",
            confidence=CERTAIN,
            evidence=(note("construct", construct), note("keyword", keyword.name)),
        )
        for keyword in call.keywords
    )
    return tuple(claims)


def _named_symbol(
    document: Document, span: CodeSpan, reference: str, *, shape: str, origin: str
) -> ExtractionOutput:
    """Return the existence claim a span makes, if it makes one."""
    if is_foreign_reference(reference):
        return ExtractionOutput()
    return ExtractionOutput.of(
        (
            build(
                ClaimDraft(
                    kind=ClaimKind.SYMBOL_EXISTS,
                    subject=reference,
                    location=document.locate(span.line),
                    raw_text=span.text,
                ),
                rule=f"{origin}.inline-symbol",
                confidence=STRONG,
                evidence=(note("construct", _INLINE), note("shape", shape)),
            ),
        )
    )


def _is_filename(reference: str) -> bool:
    """Whether a dotted span names a file rather than a symbol."""
    return reference.rpartition(".")[2].lower() in _FILE_SUFFIXES


def _is_empty_call(call: DocumentedCall, reference: str) -> bool:
    """Whether a span spells ``name()``.

    ``close()`` in prose names a method; it does not assert that the method
    takes no arguments, so it is read as existence rather than as a signature.
    """
    return reference.endswith("()") and call.signature is None and not call.keywords


def _sole_call(snippet: Snippet | None) -> DocumentedCall | None:
    """Return the call a snippet consists of, or ``None`` if it is anything else.

    An inline span must be exactly one call. Two calls means the span holds an
    expression, and reading a subexpression as documentation is how a claim gets
    attributed to something the author never wrote about.
    """
    if snippet is None:
        return None
    calls = snippet.calls()
    return calls[0] if len(calls) == 1 else None


def _line_span(source: str) -> int:
    """Return how many lines beyond the first ``source`` occupies."""
    return max(len(source.splitlines()) - 1, 0)
