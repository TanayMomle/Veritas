"""Git adapters: satisfying :class:`~veritas.core.ports.SourceProvider` from history.

:class:`~veritas.adapters.source.LocalSourceProvider` reads a working tree, which
is one revision. :class:`GitSourceProvider` reads any revision a repository holds
and can say what changed between two - which is what
:class:`~veritas.analysis.code.SemanticDiffer` needs and what ``V006`` and
``V008`` need before they can conclude anything.

Nothing here needs an install extra. Git is invoked as a subprocess rather than
through a library, because ``pygit2`` needs libgit2 wheels and ``dulwich`` is a
runtime dependency the core deliberately does not have
(``docs/adr/0003-optional-embeddings.md``), while git itself is present wherever
a checkout is. The whole of that boundary is
:mod:`veritas.adapters.git.commands`, and it spends a number of processes that is
constant in the size of the repository rather than proportional to its file
count.
"""

from veritas.adapters.git.commands import GitCatFile, ensure_revision, run_git
from veritas.adapters.git.provider import GitSourceProvider

__all__ = ["GitCatFile", "GitSourceProvider", "ensure_revision", "run_git"]
