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

from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

from veritas.shared.errors import DomainValidationError

__all__ = ["is_within", "normalize_repo_path", "relative_to_root"]

#: Characters a repository path may not contain. POSIX permits every byte but
#: ``/`` and NUL in a filename, which makes a filename an injection vector into
#: two places Veritas writes to: a terminal, where ``\x1b[`` starts a control
#: sequence that can erase the findings printed above it, and the field
#: separator of :func:`~veritas.shared.text.stable_fingerprint`, where ``\x1f``
#: lets one path impersonate a different (path, kind, subject) tuple and
#: displace its finding during deduplication.
#:
#: Rejecting them here rather than escaping them at each output is deliberate:
#: there are four renderers and one normaliser, and a name no reviewer can read
#: unambiguously is not one Veritas should carry into a report at all. The path
#: is reported as unanalysable instead, which is a diagnostic a human sees.
_CONTROL_CHARACTERS = frozenset(chr(code) for code in [*range(0x20), 0x7F])


def normalize_repo_path(path: str | PurePath) -> PurePosixPath:
    """Return ``path`` as a canonical repository-relative POSIX path.

    Raises:
        DomainValidationError: If the path is empty, absolute, drive-qualified,
            escapes the repository root via ``..``, or contains a control
            character.
    """
    raw = str(path).strip().replace("\\", "/")
    if not raw:
        raise DomainValidationError("Repository path must not be empty")
    if _CONTROL_CHARACTERS.intersection(raw):
        raise DomainValidationError(
            "Repository path must not contain control characters", path=repr(str(path))
        )

    candidate = PurePosixPath(raw)
    if candidate.is_absolute() or PureWindowsPath(str(path)).drive:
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
