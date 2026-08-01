"""Repository-relative path handling.

Veritas consumes paths from untrusted places - webhook payloads, diffs, links
inside Markdown - and later uses them to read files and to render locations in
public pull-request comments. Every such path passes through
:func:`normalize_repo_path`, which is the single point where traversal,
absolute paths and Windows separators are rejected. Storing one canonical
representation (POSIX, relative, no ``.``/``..`` segments) also means two spellings
of the same file cannot produce two different findings.
"""

from __future__ import annotations

from pathlib import Path, PurePath, PurePosixPath

from veritas.shared.errors import DomainValidationError

__all__ = ["is_within", "normalize_repo_path", "relative_to_root"]


def normalize_repo_path(path: str | PurePath) -> PurePosixPath:
    """Return ``path`` as a canonical repository-relative POSIX path.

    Raises:
        DomainValidationError: If the path is empty, absolute, drive-qualified,
            or escapes the repository root via ``..``.
    """
    raw = str(path).strip().replace("\\", "/")
    if not raw:
        raise DomainValidationError("Repository path must not be empty")

    candidate = PurePosixPath(raw)
    if candidate.is_absolute() or PurePath(str(path)).drive:
        raise DomainValidationError("Repository path must be relative", path=str(path))

    parts = tuple(part for part in candidate.parts if part not in {"", "."})
    if any(part == ".." for part in parts):
        raise DomainValidationError(
            "Repository path must not traverse outside the repository", path=str(path)
        )
    if not parts:
        raise DomainValidationError("Repository path must reference a file", path=str(path))
    return PurePosixPath(*parts)


def is_within(root: Path, candidate: Path) -> bool:
    """Return whether ``candidate`` resolves to a location inside ``root``.

    Resolves both sides first, so symlinks pointing out of the tree are caught.
    """
    try:
        resolved_root = root.resolve(strict=False)
        resolved_candidate = candidate.resolve(strict=False)
    except OSError:
        return False
    return resolved_candidate == resolved_root or resolved_root in resolved_candidate.parents


def relative_to_root(root: Path, candidate: Path) -> PurePosixPath:
    """Return ``candidate`` as a repository-relative path under ``root``.

    Raises:
        DomainValidationError: If ``candidate`` is not inside ``root``.
    """
    if not is_within(root, candidate):
        raise DomainValidationError(
            "Path is outside the repository root",
            root=str(root),
            path=str(candidate),
        )
    relative = candidate.resolve(strict=False).relative_to(root.resolve(strict=False))
    return normalize_repo_path(relative)
