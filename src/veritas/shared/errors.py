"""Exception hierarchy for Veritas.

Every failure Veritas raises deliberately inherits from :class:`VeritasError`, so
process boundaries (CLI, HTTP API, background worker) can cleanly separate an
expected domain failure from a genuine bug: anything that is *not* a
``VeritasError`` escaping the pipeline is a defect and should be reported as
such rather than swallowed.

Errors carry a structured ``context`` mapping instead of interpolating values
into the message. The logging layer emits that mapping as discrete fields, which
keeps log queries possible ("all parse failures in ``src/client.py``") without
resorting to regular expressions over free text.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

__all__ = [
    "ConfigurationError",
    "DocumentExtractionError",
    "DomainValidationError",
    "IntegrationError",
    "ParseError",
    "PublishError",
    "SourceUnavailableError",
    "StorageError",
    "UnsupportedLanguageError",
    "VeritasError",
]


class VeritasError(Exception):
    """Base class for every error raised by Veritas.

    Args:
        message: Human-readable description, safe to show to an end user.
        **context: Structured key/value pairs describing the failure. Values
            should be small and loggable; never place secrets here.
    """

    def __init__(self, message: str, /, **context: object) -> None:
        super().__init__(message)
        self.message = message
        self.context: Mapping[str, object] = MappingProxyType(dict(context))

    def __str__(self) -> str:
        if not self.context:
            return self.message
        rendered = ", ".join(f"{key}={value!r}" for key, value in sorted(self.context.items()))
        return f"{self.message} ({rendered})"

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.message!r}, context={dict(self.context)!r})"


class DomainValidationError(VeritasError, ValueError):
    """A domain object was constructed in an impossible state.

    Also inherits from :class:`ValueError` so that ordinary Python callers which
    guard construction with ``except ValueError`` keep working, while Veritas
    entry points can still catch it as a :class:`VeritasError`.
    """


class ConfigurationError(VeritasError):
    """Settings are missing, malformed, or mutually inconsistent."""


class AnalysisError(VeritasError):
    """Base class for failures inside the analysis pipeline."""


class ParseError(AnalysisError):
    """A source file could not be parsed into a symbol table.

    Recoverable by design: a single unparseable file must degrade that file's
    coverage, never abort the whole analysis run.
    """


class UnsupportedLanguageError(AnalysisError):
    """No language adapter is registered for the requested file."""


class DocumentExtractionError(AnalysisError):
    """A documentation source could not be turned into claims."""


class IntegrationError(VeritasError):
    """Base class for failures caused by an external system."""


class SourceUnavailableError(IntegrationError):
    """Repository contents could not be read at the requested revision."""


class PublishError(IntegrationError):
    """An analysis report could not be delivered to its destination."""


class StorageError(VeritasError):
    """A report could not be persisted or retrieved."""
