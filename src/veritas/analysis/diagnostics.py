"""Diagnostics: everything the engine could not analyse, said out loud.

An analysis that quietly skips a file reports zero findings for it, and zero
findings is indistinguishable from honest documentation. Whenever coverage is
reduced - a file too large to parse, a syntax error, two declarations competing
for one qualified name - the engine records a :class:`Diagnostic` instead of
dropping the fact on the floor.

Diagnostics are not findings. They make no claim about documentation; they
describe the limits of what was inspected, and they travel with the counters in
:class:`~veritas.core.models.AnalysisStats`, which say *how much* was skipped but
never *what*.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

from veritas.core.models.location import SourceLocation
from veritas.core.ports.source import SourceProvider
from veritas.shared.errors import DomainValidationError, SourceUnavailableError

__all__ = ["Diagnostic", "DiagnosticCode", "oversized_reason"]


def oversized_reason(
    provider: SourceProvider, path: PurePosixPath, revision: str, ceiling: int
) -> str | None:
    """Return why ``path`` exceeds ``ceiling``, or ``None`` to go ahead and read it.

    Asked *before* the file is read. The ceiling exists so that a repository
    cannot exhaust memory, and a ceiling checked against the length of something
    already in memory cannot do that: a four-gigabyte file is four gigabytes
    resident by the time it is measured. Where a provider can answer from
    metadata - a ``stat`` on a working tree - the file is refused unread.

    A provider that answers ``None`` has not failed; it has said the size is not
    known without reading, and the caller falls back to checking what it read,
    which is where the ceiling was enforced before this existed.
    """
    try:
        declared = provider.size(path, revision)
    except SourceUnavailableError:
        # Unreadable for a reason the read itself will report properly, with the
        # provider's own message. Not this function's business to pre-empt.
        return None
    if declared is None or declared <= ceiling:
        return None
    return f"The file is {declared} bytes, above the {ceiling} byte ceiling"


class DiagnosticCode(StrEnum):
    """Why a piece of the repository is missing from the analysis."""

    #: The file could not be parsed; no symbol in it was indexed.
    PARSE_FAILED = "parse_failed"
    #: The file exceeded the configured size ceiling and was not read.
    FILE_TOO_LARGE = "file_too_large"
    #: The file was listed at the revision but could not be retrieved.
    FILE_MISSING = "file_missing"
    #: The file exists but its contents could not be decoded as text.
    FILE_UNREADABLE = "file_unreadable"
    #: Two declarations claimed one qualified name; the later one was dropped.
    DUPLICATE_SYMBOL = "duplicate_symbol"
    #: A documented example was not valid code; no claim was taken from it.
    EXAMPLE_UNPARSEABLE = "example_unparseable"
    #: Documentation asserted something about a symbol it never named, and no
    #: symbol could be attributed deterministically. The claim was not invented.
    CLAIM_SUBJECT_UNKNOWN = "claim_subject_unknown"
    #: The base revision of a comparison was indexed incompletely, so the diff
    #: that explains a contradiction may be missing changes. Reported once per
    #: run rather than per file: a base failure does not reduce coverage of the
    #: answer - verdicts rest on the head table - it weakens the explanation.
    BASE_REVISION_DEGRADED = "base_revision_degraded"


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """One thing the engine could not do, and where.

    Attributes:
        code: The machine-readable reason, for filtering and for tests.
        message: Human-readable detail. Complete on its own - a reader should
            not have to consult the code to understand it.
        location: Where the problem is, when it can be attributed to a place.
        subject: The qualified name or path the diagnostic is about, when one
            exists. Kept separate from the message so it can be grouped on.
    """

    code: DiagnosticCode
    message: str
    location: SourceLocation | None = None
    subject: str | None = None

    def __post_init__(self) -> None:
        if not self.message.strip():
            raise DomainValidationError("Diagnostic must carry a message", code=self.code.value)

    @property
    def sort_key(self) -> tuple[str, int, str, str]:
        """Ordering key for deterministic output: file, then line, then code."""
        path = str(self.location.path) if self.location is not None else ""
        line = self.location.start_line if self.location is not None else 0
        return (path, line, self.code.value, self.subject or "")

    def __str__(self) -> str:
        prefix = f"{self.location} " if self.location is not None else ""
        return f"{prefix}{self.code.value}: {self.message}"
