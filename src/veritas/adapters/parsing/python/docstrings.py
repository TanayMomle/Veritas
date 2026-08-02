"""Lifting docstrings out of Python source as documents.

A docstring is documentation that happens to live inside a code file. To be
verifiable it needs two things the symbol table does not carry: the exact lines
it occupies, so a finding cites something a reader can open, and the declaration
it is attached to, so its claims have a subject.

Both come from one walk of the tree. Every ``class`` and ``def`` node is visited
- including nested ones - and each docstring is reported together with the span
of the declaration that owns it. Pairing is then the collector's job and is done
by exact span equality against the symbol table, which has a useful consequence:
a docstring inside a nested function reports a span no indexed symbol has, so it
pairs with nothing and is recorded as a gap. It is never blamed on the enclosing
function, which is what a proximity rule would do.

The docstring's own recogniser is shared with the indexer rather than
reimplemented. An f-string in the first statement is not a docstring, and two
opinions about that would mean extracting claims from text no symbol admits to
having.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from veritas.adapters.parsing.nodes import field_of, location_of
from veritas.adapters.parsing.python.bodies import docstring_nodes
from veritas.adapters.parsing.python.literals import string_value
from veritas.adapters.parsing.treesitter import ParsedSource, parse_source, python_parser
from veritas.analysis.docs.sections import dedent_lines
from veritas.analysis.docs.sources import DocumentSource, ExtractedDocument
from veritas.core.models.documents import Document, DocumentKind
from veritas.core.models.location import SourceLocation

if TYPE_CHECKING:  # pragma: no cover - import-time typing only
    from pathlib import PurePosixPath

    from tree_sitter import Node, Parser

__all__ = ["PythonDocstringSource"]

_CLASS_DEFINITION: Final = "class_definition"
_FUNCTION_DEFINITION: Final = "function_definition"
_DEFINITIONS: Final[frozenset[str]] = frozenset({_CLASS_DEFINITION, _FUNCTION_DEFINITION})


class PythonDocstringSource(DocumentSource):
    """Reads every docstring in a Python file as its own document.

    The parser is built during construction, so a missing ``parsing`` extra is
    reported by the composition root rather than by the twentieth file of a run.
    """

    def __init__(self) -> None:
        """Build the source.

        Raises:
            ConfigurationError: If the ``parsing`` extra is not installed.
        """
        self._parser: Parser = python_parser()

    @property
    def name(self) -> str:
        return "python-docstring"

    @property
    def file_extensions(self) -> frozenset[str]:
        return frozenset({".py"})

    def documents(self, path: PurePosixPath, source: str) -> tuple[ExtractedDocument, ...]:
        """Return every docstring in ``source``, in source order.

        Raises:
            ParseError: If the file has a syntax error. It is not indexed and
                the run continues, exactly as it does for symbols.
        """
        parsed = parse_source(self._parser, source, path=path)
        found: list[ExtractedDocument] = []

        module = _document(parsed.root, parsed, path, _module_span(parsed, path))
        if module is not None:
            found.append(module)

        stack: list[Node] = [parsed.root]
        while stack:
            node = stack.pop()
            if node.type in _DEFINITIONS:
                declared = _document(
                    field_of(node, "body"), parsed, path, location_of(node, path)
                )
                if declared is not None:
                    found.append(declared)
            stack.extend(reversed(node.children))

        return tuple(sorted(found, key=lambda item: item.document.line_offset))


def _module_span(parsed: ParsedSource, path: PurePosixPath) -> SourceLocation:
    """Return the span the module symbol occupies, as the indexer records it."""
    return SourceLocation(path=path, start_line=1, end_line=parsed.line_count)


def _document(
    body: Node | None, parsed: ParsedSource, path: PurePosixPath, owner: SourceLocation
) -> ExtractedDocument | None:
    """Return the docstring document ``body`` opens with, or ``None``."""
    if body is None:
        return None
    _, literal = docstring_nodes(body, parsed.data)
    if literal is None:
        return None
    text = string_value(literal, parsed.data)
    if text is None:
        return None
    return ExtractedDocument(
        document=Document(
            path=path,
            content=_normalize_indentation(text),
            kind=DocumentKind.DOCSTRING,
            # The document's first line is the line the opening quote is on, so
            # a location inside it maps straight back onto the file.
            line_offset=literal.start_point[0],
        ),
        owner=owner,
    )


def _normalize_indentation(text: str) -> str:
    """Remove the declaration's indentation without changing the line count.

    The first line follows the opening quote and carries no indentation of its
    own, so it is held out of the calculation and put back unchanged. Every
    other line is dedented together, which is what makes a section header
    detectable at a stable column while keeping every claim's line number true.
    """
    lines = text.splitlines()
    if len(lines) <= 1:
        return text
    return "\n".join(dedent_lines(lines, skip_first=True))
