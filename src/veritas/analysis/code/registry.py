"""Choosing a language adapter for a file.

The engine is told which adapters exist; it never discovers them. A registry
built by the composition root - the CLI today, the worker later - is what keeps
``veritas.analysis`` free of any import of ``veritas.adapters``, and what lets a
test index a repository with a fake adapter and no parser at all.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from veritas.core.ports.language import LanguageAdapter
from veritas.shared.errors import ConfigurationError

__all__ = ["LanguageRegistry"]


@dataclass(frozen=True, slots=True)
class LanguageRegistry:
    """An immutable set of language adapters, keyed by file extension."""

    adapters: tuple[LanguageAdapter, ...] = ()

    def __post_init__(self) -> None:
        # Two adapters claiming ``.py`` would make the symbol table depend on
        # construction order, which is a wrong answer that only reproduces
        # sometimes. It is a composition-root mistake, so it fails loudly there.
        seen: dict[str, str] = {}
        for adapter in self.adapters:
            for extension in adapter.file_extensions:
                owner = seen.setdefault(extension, adapter.language)
                if owner != adapter.language:
                    raise ConfigurationError(
                        "Two language adapters claim the same file extension",
                        extension=extension,
                        languages=sorted({owner, adapter.language}),
                    )

    @classmethod
    def of(cls, *adapters: LanguageAdapter) -> LanguageRegistry:
        """Return a registry over ``adapters``."""
        return cls(adapters=adapters)

    def adapter_for(self, path: PurePosixPath) -> LanguageAdapter | None:
        """Return the adapter that can parse ``path``, or ``None``."""
        for adapter in self.adapters:
            if adapter.supports(path):
                return adapter
        return None

    def supports(self, path: PurePosixPath) -> bool:
        """Return whether any adapter can parse ``path``."""
        return self.adapter_for(path) is not None

    @property
    def languages(self) -> frozenset[str]:
        """Every language this registry can parse."""
        return frozenset(adapter.language for adapter in self.adapters)
