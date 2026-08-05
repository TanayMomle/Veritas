"""The entry point: arguments in, exit code out.

``main`` takes its streams as arguments and returns rather than exits, so an
integration test runs the real command line in-process and reads what a user
would have seen. ``sys.exit`` happens in exactly one place, the console-script
shim at the bottom.

The error boundary is here and nowhere else. ``veritas.shared.errors`` divides
the world in two - a :class:`~veritas.shared.errors.VeritasError` is a failure
Veritas anticipated, and anything else is a defect - and this module is where
that division becomes an exit code a script can branch on. A traceback is shown
to nobody: an expected failure prints one line naming what to fix, and an
unexpected one is logged with its stack for a bug report.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from typing import IO

from veritas.analysis.pipeline import Clock
from veritas.cli.commands.analyze import analyze
from veritas.cli.exits import ExitCode
from veritas.cli.options import AnalyzeOptions, Verbosity
from veritas.cli.parser import parse_options
from veritas.shared.config import Settings, load_settings, reset_settings_cache
from veritas.shared.errors import ConfigurationError, IntegrationError
from veritas.shared.logging import configure_logging, get_logger

__all__ = ["main", "run"]

_LOG = get_logger(__name__)

#: Log level per verbosity. The report is not logging: these levels govern what
#: the engine says about itself, never what it found.
_LOG_LEVELS = {
    Verbosity.QUIET: "ERROR",
    Verbosity.NORMAL: "WARNING",
    Verbosity.VERBOSE: "DEBUG",
}


def run(
    argv: Sequence[str],
    *,
    stdout: IO[str],
    stderr: IO[str],
    clock: Clock | None = None,
) -> ExitCode:
    """Run one invocation against explicit streams.

    Never raises: every failure becomes an exit code, which is the contract a
    caller in a shell already relies on.
    """
    try:
        options = _parse(argv, stdout=stdout, stderr=stderr)
    except SystemExit as exit_request:
        return _requested(exit_request)

    try:
        settings = _settings(options, stderr=stderr)
        return analyze(options, settings, stdout=stdout, stderr=stderr, clock=clock)
    except KeyboardInterrupt:
        stderr.write("veritas: interrupted\n")
        return ExitCode.INTERRUPTED
    except Exception as error:
        code = _code_for(error)
        if code is ExitCode.INTERNAL:
            _LOG.exception("analysis failed unexpectedly")
        return _failed(stderr, error, code)


def main(argv: Sequence[str] | None = None) -> int:
    """Console-script entry point. Returns the code the process exits with."""
    return int(
        run(
            sys.argv[1:] if argv is None else argv,
            stdout=sys.stdout,
            stderr=sys.stderr,
        )
    )


def _parse(argv: Sequence[str], *, stdout: IO[str], stderr: IO[str]) -> AnalyzeOptions:
    """Parse ``argv``, with argparse's own output sent to the given streams."""
    with redirect_stdout(stdout), redirect_stderr(stderr):
        return parse_options(argv)


def _settings(options: AnalyzeOptions, *, stderr: IO[str]) -> Settings:
    """Return the process settings, with logging configured to match ``options``.

    The cache is discarded first: a process may run ``run`` more than once - a
    test suite does - and stale settings would silently ignore the environment
    the second call was given.

    Logs go to the same stream as errors and progress, because none of them are
    the command's output: ``--format json`` must leave standard output holding
    one parseable document and nothing else.
    """
    reset_settings_cache()
    settings = load_settings()
    configure_logging(
        level=_LOG_LEVELS[options.verbosity],
        log_format=settings.log_format,
        stream=stderr,
    )
    return settings


def _code_for(error: BaseException) -> ExitCode:
    """Return the exit code ``error`` maps to.

    A :class:`~veritas.shared.errors.VeritasError` that is neither a
    configuration nor an integration failure is a broken invariant reaching the
    surface, which ``shared/errors.py`` says cannot happen in normal operation -
    so it is reported as a defect rather than as a repository Veritas could not
    read.
    """
    if isinstance(error, ConfigurationError):
        return ExitCode.CONFIGURATION
    if isinstance(error, IntegrationError):
        return ExitCode.IO_ERROR
    return ExitCode.INTERNAL


def _requested(exit_request: SystemExit) -> ExitCode:
    """Return the code argparse asked for, for ``--help``, ``--version`` or misuse."""
    code = exit_request.code
    if code is None or code == 0:
        return ExitCode.OK
    return ExitCode.USAGE


def _failed(stderr: IO[str], error: BaseException, code: ExitCode) -> ExitCode:
    """Report ``error`` on one line and return the code it maps to."""
    stderr.write(f"veritas: error: {error}\n")
    return code


if __name__ == "__main__":  # pragma: no cover - exercised as a script
    sys.exit(main())
