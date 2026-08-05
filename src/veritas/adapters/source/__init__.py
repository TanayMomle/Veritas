"""Source adapters: satisfying :class:`~veritas.core.ports.SourceProvider`.

One implementation ships today. :class:`LocalSourceProvider` reads a directory
on this machine, which is what makes ``veritas analyze .`` possible with no
network, no clone and no forge - the property
``docs/adr/0002-hexagonal-architecture.md`` builds the CLI first to prove.

Unlike the parsing adapters, nothing here needs an install extra: reading a
directory is standard library only.
"""

from veritas.adapters.source.local import (
    EXCLUDED_DIRECTORIES,
    WORKTREE,
    LocalSourceProvider,
)

__all__ = ["EXCLUDED_DIRECTORIES", "WORKTREE", "LocalSourceProvider"]
