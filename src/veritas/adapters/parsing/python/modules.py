"""Turning a repository path into the dotted name documentation would use.

``src/mypkg/client.py`` is written ``mypkg.client`` in every import statement and
every README, so that is the name the symbol table indexes it under. Getting
this wrong is not cosmetic: a qualified name is the join key between a claim and
the code, and ``src.mypkg.client.Client`` would also be rendered verbatim in a
pull-request comment.

No name is ever repaired. A path segment that is not an identifier
(``my-pkg/util.py``) is carried through as written, so the symbol simply fails to
resolve - which is the honest outcome, and a quieter failure than inventing a
name that matches nothing a reader would recognise.
"""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Final

__all__ = ["DEFAULT_SOURCE_ROOTS", "PACKAGE_INITIALIZER", "module_name"]

#: Directory names that hold code without being part of its import path. The
#: src-layout is the only widespread one; anything else is project-specific and
#: is passed in by the caller rather than guessed at here.
DEFAULT_SOURCE_ROOTS: Final[frozenset[str]] = frozenset({"src"})

PACKAGE_INITIALIZER: Final = "__init__"


def module_name(path: PurePosixPath, *, source_roots: frozenset[str] = DEFAULT_SOURCE_ROOTS) -> str:
    """Return the dotted module name for a repository-relative ``path``.

    ``src/mypkg/client.py`` becomes ``mypkg.client``; ``mypkg/__init__.py``
    becomes ``mypkg``, because that is what an importer writes.
    """
    segments = list(path.parts)
    while len(segments) > 1 and segments[0] in source_roots:
        segments.pop(0)

    stem = PurePosixPath(segments[-1]).stem
    segments[-1] = stem
    if stem == PACKAGE_INITIALIZER and len(segments) > 1:
        segments.pop()

    return ".".join(segments)
