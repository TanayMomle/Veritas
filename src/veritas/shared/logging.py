"""Structured logging for Veritas.

Two formatters are provided:

* ``console`` - compact, human-readable, used by the CLI.
* ``json``    - one JSON object per line, used by the API and worker so that a
  log aggregator can index fields rather than parse prose.

Both emit the same data. Contextual fields are attached with :func:`log_context`,
a :class:`~contextvars.ContextVar`-backed scope that survives ``await`` points
and therefore correctly tags every record produced while handling one analysis
run - which is the only reliable way to correlate webhook-driven work.

Library modules must only call :func:`get_logger`. Handler configuration is the
exclusive responsibility of an entry point, via :func:`configure_logging`.
"""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from types import MappingProxyType
from typing import IO, Final, Literal

__all__ = [
    "LogFormat",
    "configure_logging",
    "current_log_context",
    "get_logger",
    "log_context",
]

LogFormat = Literal["console", "json"]

ROOT_LOGGER_NAME: Final = "veritas"

_EMPTY_CONTEXT: Final[Mapping[str, object]] = MappingProxyType({})
_CONTEXT: ContextVar[Mapping[str, object]] = ContextVar(
    "veritas_log_context", default=_EMPTY_CONTEXT
)

# Attributes present on every LogRecord. Anything outside this set was supplied
# by the caller through `extra=` and is therefore payload we want to emit.
_RESERVED_RECORD_ATTRS: Final[frozenset[str]] = frozenset(
    vars(logging.LogRecord("", 0, "", 0, "", None, None))
) | {"message", "asctime", "taskName"}


def current_log_context() -> Mapping[str, object]:
    """Return the contextual fields currently in scope."""
    return _CONTEXT.get()


@contextmanager
def log_context(**fields: object) -> Iterator[None]:
    """Attach ``fields`` to every log record emitted inside this scope.

    Scopes nest; inner keys shadow outer ones. The previous context is restored
    on exit, including when the body raises.
    """
    token = _CONTEXT.set({**_CONTEXT.get(), **fields})
    try:
        yield
    finally:
        _CONTEXT.reset(token)


def _record_payload(record: logging.LogRecord) -> dict[str, object]:
    """Merge scoped context with per-call ``extra`` fields."""
    payload: dict[str, object] = dict(_CONTEXT.get())
    payload.update(
        {
            key: value
            for key, value in vars(record).items()
            if key not in _RESERVED_RECORD_ATTRS and not key.startswith("_")
        }
    )
    return payload


class JsonFormatter(logging.Formatter):
    """Render each record as a single-line JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        document: dict[str, object] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        payload = _record_payload(record)
        if payload:
            document.update(payload)
        if record.exc_info:
            document["exception"] = self.formatException(record.exc_info)
        return json.dumps(document, default=repr, separators=(",", ":"))


class ConsoleFormatter(logging.Formatter):
    """Render each record as ``HH:MM:SS LEVEL logger message key=value``."""

    def format(self, record: logging.LogRecord) -> str:
        payload = _record_payload(record)
        suffix = ""
        if payload:
            suffix = " " + " ".join(f"{key}={value!r}" for key, value in sorted(payload.items()))
        line = (
            f"{self.formatTime(record, '%H:%M:%S')} "
            f"{record.levelname:<8}"
            f"{record.name} "
            f"{record.getMessage()}{suffix}"
        )
        if record.exc_info:
            line = f"{line}\n{self.formatException(record.exc_info)}"
        return line


def configure_logging(
    level: int | str = logging.INFO,
    log_format: LogFormat = "console",
    stream: IO[str] | None = None,
) -> None:
    """Install a single Veritas log handler. Safe to call more than once.

    Only entry points should call this. Logs are written to ``stderr`` by
    default so that machine-readable command output on ``stdout`` stays clean
    and pipeable.
    """
    formatter: logging.Formatter = JsonFormatter() if log_format == "json" else ConsoleFormatter()
    handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
    handler.setFormatter(formatter)

    logger = logging.getLogger(ROOT_LOGGER_NAME)
    for existing in tuple(logger.handlers):
        logger.removeHandler(existing)
        existing.close()
    logger.addHandler(handler)
    logger.setLevel(level)
    # Veritas owns its own handler; do not duplicate records into the root logger.
    logger.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Return the Veritas logger for ``name``.

    Accepts a dotted module name (typically ``__name__``) and normalises it so
    every logger lives under the ``veritas`` hierarchy, regardless of how the
    calling module was imported.
    """
    if name == ROOT_LOGGER_NAME or name.startswith(f"{ROOT_LOGGER_NAME}."):
        return logging.getLogger(name)
    return logging.getLogger(f"{ROOT_LOGGER_NAME}.{name}")
