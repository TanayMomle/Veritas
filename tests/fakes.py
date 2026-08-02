"""Test doubles for the ports the engine depends on.

Kept beside :mod:`tests.factories` - factories build domain objects, fakes
implement behaviour. Both exist so a test states only what it is about.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath

from veritas.core.models import Symbol
from veritas.core.ports import LanguageAdapter, SourceProvider
from veritas.shared.errors import ParseError, SourceUnavailableError


class InMemorySourceProvider(SourceProvider):
    """A repository held in a dictionary.

    Two revisions, no clone, no network - which is the whole point of
    ``SourceProvider`` being three read-only methods.
    """

    def __init__(
        self,
        revisions: Mapping[str, Mapping[str, str]],
        *,
        identifier: str = "acme/widgets",
        unreadable: frozenset[str] = frozenset(),
    ) -> None:
        """Build the provider.

        Args:
            revisions: ``{revision: {path: contents}}``.
            identifier: What the repository is called.
            unreadable: Paths that raise instead of returning contents, standing
                in for a binary blob or a broken encoding.
        """
        self._revisions = revisions
        self._identifier = identifier
        self._unreadable = unreadable

    @property
    def identifier(self) -> str:
        return self._identifier

    def list_files(self, revision: str, prefixes: Sequence[str] = ()) -> tuple[PurePosixPath, ...]:
        files = self._files(revision)
        return tuple(
            PurePosixPath(path)
            for path in sorted(files)
            if not prefixes or any(path.startswith(prefix) for prefix in prefixes)
        )

    def read_text(self, path: PurePosixPath, revision: str) -> str | None:
        if str(path) in self._unreadable:
            raise SourceUnavailableError("Contents are not decodable text", path=str(path))
        return self._files(revision).get(str(path))

    def changed_paths(self, base_revision: str, head_revision: str) -> tuple[PurePosixPath, ...]:
        base = self._files(base_revision)
        head = self._files(head_revision)
        changed = {path for path in base.keys() | head.keys() if base.get(path) != head.get(path)}
        return tuple(PurePosixPath(path) for path in sorted(changed))

    def _files(self, revision: str) -> Mapping[str, str]:
        try:
            return self._revisions[revision]
        except KeyError:
            raise SourceUnavailableError("Unknown revision", revision=revision) from None


class StaticLanguageAdapter(LanguageAdapter):
    """An adapter that returns prepared symbols, or fails on demand.

    Lets the indexer be tested for what it does with an adapter's answers
    without dragging a grammar - and a parser's real behaviour - into the test.
    """

    def __init__(
        self,
        symbols: Mapping[str, Sequence[Symbol]] | None = None,
        *,
        language: str = "python",
        extensions: frozenset[str] = frozenset({".py"}),
        failing: frozenset[str] = frozenset(),
    ) -> None:
        self._symbols = symbols or {}
        self._language = language
        self._extensions = extensions
        self._failing = failing

    @property
    def language(self) -> str:
        return self._language

    @property
    def file_extensions(self) -> frozenset[str]:
        return self._extensions

    def parse(self, path: PurePosixPath, source: str) -> tuple[Symbol, ...]:
        del source
        if str(path) in self._failing:
            raise ParseError("File contains a syntax error", path=str(path), line=7)
        return tuple(self._symbols.get(str(path), ()))
