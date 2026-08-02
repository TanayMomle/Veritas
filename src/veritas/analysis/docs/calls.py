"""What a documented Python snippet says about an interface.

Two shapes of documented call exist, and telling them apart is the whole of this
module:

``fetch(url, timeout=30)``
    Every positional argument is a bare identifier. Nobody calls a function with
    a variable named ``url`` by coincidence - the author is writing the
    *interface*, using parameter names as placeholders. This maps onto a
    :class:`~veritas.core.models.Signature` exactly, so it becomes a signature
    claim.

``fetch("https://api.example.com", timeout=30)``
    A real value in a positional slot. The author is showing *usage*. There is
    no honest way to name that argument as a parameter, so no signature is
    built; the call becomes a usage claim and each keyword becomes a claim of
    its own.

The split is not a convenience. :class:`~veritas.core.models.Parameter` requires
an identifier for a name, and inventing one - ``arg0``, or the literal's text -
would put a fabricated parameter into a claim that a verifier then reports on.

Calls to builtins and to the standard library are dropped. ``print(...)`` and
``json.dumps(...)`` appear in examples constantly and are never the repository's
own interface; claiming they exist would put a permanent unresolvable reference
into every result.
"""

from __future__ import annotations

import ast
import builtins
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from veritas.analysis.docs.python_source import dotted_name, parse_module, segment
from veritas.core.models.symbols import Parameter, ParameterKind, Signature
from veritas.shared.errors import DomainValidationError

__all__ = [
    "DOCTEST_CONTINUATION",
    "DOCTEST_PROMPT",
    "DocumentedCall",
    "DocumentedImport",
    "DocumentedKeyword",
    "Snippet",
    "is_foreign_reference",
    "read_snippet",
    "strip_doctest_prompts",
]

DOCTEST_PROMPT: Final = ">>> "
DOCTEST_CONTINUATION: Final = "... "

_BUILTIN_NAMES: Final[frozenset[str]] = frozenset(dir(builtins))
_STDLIB_NAMES: Final[frozenset[str]] = frozenset(sys.stdlib_module_names)
_FOREIGN_ROOTS: Final[frozenset[str]] = _BUILTIN_NAMES | _STDLIB_NAMES

#: Argument-value shapes a signature claim may carry. A call, a comprehension or
#: an f-string as a default is documentation of usage, not of an interface.
_VALUE_NODES: Final[tuple[type[ast.expr], ...]] = (ast.Constant, ast.Name, ast.Attribute)


@dataclass(frozen=True, slots=True)
class DocumentedKeyword:
    """One keyword argument of a documented call.

    ``text`` is the whole ``name=value`` fragment as written. Each keyword is a
    separate assertion about the interface, and quoting the fragment rather than
    the enclosing call is what keeps two of them in one call distinguishable -
    :attr:`~veritas.core.models.Claim.identity` is built from the quoted text.
    """

    name: str
    value: str
    text: str
    line: int


@dataclass(frozen=True, slots=True)
class DocumentedCall:
    """One call written in documentation.

    Attributes:
        callee: Dotted name being called, after any receiver written in the same
            snippet has been resolved to the type that bound it.
        text: The call's source text, verbatim.
        start_line: 1-indexed line within the snippet.
        end_line: 1-indexed inclusive end line within the snippet.
        keywords: The keyword arguments, in order.
        signature: The interface this call spells, when it spells one.
    """

    callee: str
    text: str
    start_line: int
    end_line: int
    keywords: tuple[DocumentedKeyword, ...] = ()
    signature: Signature | None = None

    @property
    def is_interface_shaped(self) -> bool:
        """Whether the call documents an interface rather than a use of one."""
        return self.signature is not None


@dataclass(frozen=True, slots=True)
class DocumentedImport:
    """One name a documented snippet imports.

    Attributes:
        name: The dotted origin - ``from a.b import c`` yields ``a.b.c``.
        text: The import statement's source text.
        line: 1-indexed line within the snippet.
    """

    name: str
    text: str
    line: int


@dataclass(frozen=True, slots=True)
class Snippet:
    """A documented snippet that parsed, and the text it parsed from."""

    source: str
    tree: ast.Module

    def receivers(self) -> Mapping[str, str]:
        """Return the type each local name was bound to by a constructor call.

        ``client = Client(...)`` followed by ``client.fetch(url)`` is how every
        README shows an API. Without this the documented call is about
        ``client.fetch``, a name no symbol table contains, and a rule that reads
        "documents a symbol that does not exist" would fire on every example.

        Three conditions keep it a deduction rather than a guess: the name is
        assigned exactly once in the snippet, the value is a call, and the thing
        called is spelled the way Python spells a class. Anything else - a
        factory function, a rebinding, an unpacking - leaves the receiver alone.
        """
        assignments: dict[str, str | None] = {}
        for node in ast.walk(self.tree):
            if not isinstance(node, ast.Assign) or len(node.targets) != 1:
                continue
            target = node.targets[0]
            if not isinstance(target, ast.Name):
                continue
            if target.id in assignments:
                assignments[target.id] = None  # reassigned: no single answer
                continue
            assignments[target.id] = _constructed_type(node.value)
        return MappingProxyType(
            {name: bound for name, bound in assignments.items() if bound is not None}
        )

    def calls(self) -> tuple[DocumentedCall, ...]:
        """Return every call worth claiming, in source order."""
        receivers = self.receivers()
        found = [
            call
            for node in ast.walk(self.tree)
            if isinstance(node, ast.Call)
            for call in (self._call(node, receivers),)
            if call is not None
        ]
        return tuple(sorted(found, key=lambda call: (call.start_line, call.text)))

    def imports(self) -> tuple[DocumentedImport, ...]:
        """Return every name imported from outside the standard library."""
        found: list[DocumentedImport] = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                found.extend(self._plain_imports(node))
            elif isinstance(node, ast.ImportFrom):
                found.extend(self._from_imports(node))
        return tuple(sorted(found, key=lambda item: (item.line, item.name)))

    def _call(self, node: ast.Call, receivers: Mapping[str, str]) -> DocumentedCall | None:
        """Return the claimable call ``node`` is, or ``None``."""
        written = dotted_name(node.func)
        if written is None:
            return None
        callee = _rebind(written, receivers)
        if is_foreign_reference(callee):
            return None
        text = segment(self.source, node)
        if text is None:
            return None
        return DocumentedCall(
            callee=callee,
            text=text,
            start_line=node.lineno,
            end_line=node.end_lineno if node.end_lineno is not None else node.lineno,
            keywords=self._keywords(node),
            signature=self._signature(node),
        )

    def _keywords(self, node: ast.Call) -> tuple[DocumentedKeyword, ...]:
        """Return the keyword arguments of one call, in written order."""
        found: list[DocumentedKeyword] = []
        for keyword in node.keywords:
            if keyword.arg is None:
                continue
            value = segment(self.source, keyword.value)
            written = segment(self.source, keyword)
            if value is None or written is None:
                continue
            found.append(
                DocumentedKeyword(
                    name=keyword.arg,
                    value=value,
                    text=written,
                    line=keyword.value.lineno,
                )
            )
        return tuple(found)

    def _signature(self, node: ast.Call) -> Signature | None:
        """Return the interface ``node`` spells, or ``None`` if it spells usage."""
        if not node.args and not node.keywords:
            # ``close()`` in prose names a method; it does not assert an arity.
            return None
        parameters: list[Parameter] = []
        for position, argument in enumerate(node.args):
            if not isinstance(argument, ast.Name):
                return None
            parameters.append(
                Parameter(
                    name=argument.id,
                    kind=ParameterKind.POSITIONAL_OR_KEYWORD,
                    position=position,
                )
            )
        for offset, keyword in enumerate(node.keywords, start=len(node.args)):
            if not isinstance(keyword.value, _VALUE_NODES):
                return None
            value = segment(self.source, keyword.value)
            if value is None or keyword.arg is None:
                return None
            parameters.append(
                Parameter(
                    name=keyword.arg,
                    kind=ParameterKind.KEYWORD_ONLY,
                    position=offset,
                    default=value,
                )
            )
        try:
            return Signature(parameters=tuple(parameters))
        except DomainValidationError:
            # The same name twice - ``fetch(timeout, timeout=30)``. Python would
            # reject the call, so documentation showing it asserts nothing.
            return None

    def _plain_imports(self, node: ast.Import) -> tuple[DocumentedImport, ...]:
        """Return the bindings ``import a.b`` introduces."""
        text = segment(self.source, node) or ""
        return tuple(
            DocumentedImport(name=alias.name, text=text, line=node.lineno)
            for alias in node.names
            if not _is_stdlib(alias.name)
        )

    def _from_imports(self, node: ast.ImportFrom) -> tuple[DocumentedImport, ...]:
        """Return the bindings ``from a.b import c`` introduces."""
        if node.module is None or _is_stdlib(node.module):
            return ()
        text = segment(self.source, node) or ""
        return tuple(
            DocumentedImport(
                name=f"{node.module}.{alias.name}",
                text=text,
                line=node.lineno,
            )
            for alias in node.names
            if alias.name != "*"
        )


def read_snippet(source: str) -> Snippet | None:
    """Return the parsed snippet, or ``None`` if it is not valid Python."""
    prepared = strip_doctest_prompts(source)
    tree = parse_module(prepared)
    return None if tree is None else Snippet(source=prepared, tree=tree)


def strip_doctest_prompts(source: str) -> str:
    """Remove ``>>>`` prompts from a doctest session, preserving line count.

    Applied only when the first non-blank line carries a prompt, which is what
    makes the snippet a session rather than a program that happens to mention
    one. Expected-output lines are then blanked rather than kept: they are what
    the code *printed*, and parsing them as code is how an example turns into a
    claim nobody made. Line count is preserved so every claim still points at
    the line that produced it.
    """
    lines = source.splitlines()
    opening = next((line for line in lines if line.strip()), None)
    if opening is None or not _is_prompted(opening):
        return source
    return "\n".join(_unprompt(line) if _is_prompted(line) else "" for line in lines)


def _is_prompted(line: str) -> bool:
    """Whether ``line`` is a doctest input line."""
    stripped = line.lstrip()
    return stripped.startswith((DOCTEST_PROMPT.strip(), DOCTEST_CONTINUATION.strip()))


def _unprompt(line: str) -> str:
    """Return ``line`` with its doctest prompt replaced by spaces."""
    stripped = line.lstrip()
    if not _is_prompted(line):
        return line
    indent = len(line) - len(stripped)
    remainder = stripped[len(DOCTEST_PROMPT) :] if len(stripped) > len(DOCTEST_PROMPT) else ""
    return " " * indent + remainder


def _constructed_type(value: ast.expr) -> str | None:
    """Return the class a value was constructed from, or ``None``.

    ``Client()`` and ``mypkg.Client()`` qualify; ``get_client()`` does not.
    Capitalisation is Python's own convention for a class, and it is the same
    kind of convention the symbol table already reads when it decides that a
    leading underscore means private.
    """
    if not isinstance(value, ast.Call):
        return None
    called = dotted_name(value.func)
    if called is None:
        return None
    final = called.rpartition(".")[2]
    return called if final[:1].isupper() else None


def _rebind(callee: str, receivers: Mapping[str, str]) -> str:
    """Replace a receiver name with the type the snippet bound it to."""
    head, separator, tail = callee.partition(".")
    bound = receivers.get(head)
    return f"{bound}{separator}{tail}" if bound is not None and separator else callee


def is_foreign_reference(name: str) -> bool:
    """Whether a dotted name belongs to Python rather than to the repository.

    Decided on the first segment alone: ``json.dumps`` is rooted in the standard
    library and ``str.lower`` in a builtin, and neither is an interface the
    repository under analysis can be asked to still provide. A project that
    names its own module ``types`` loses those claims - a false negative, taken
    knowingly, in exchange for never accusing a README of documenting a symbol
    that was never the repository's to begin with.
    """
    return name.partition(".")[0] in _FOREIGN_ROOTS


def _is_stdlib(name: str) -> bool:
    """Whether a dotted name is rooted in the standard library."""
    return name.partition(".")[0] in _STDLIB_NAMES
