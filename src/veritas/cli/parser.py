"""The command line, described once.

``argparse`` rather than a framework, because ``pip install veritas`` pulls
nothing (``docs/adr/0003-optional-embeddings.md``) and a CLI dependency would be
the first exception to that. The surface is one command and six options; the
standard library is adequate and the promise is worth more.

The structure is a subcommand from the start - ``veritas analyze <path>`` rather
than ``veritas <path>`` - so that a second command does not have to break the
first one's flags to exist.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from veritas import __version__
from veritas.cli.options import AnalyzeOptions, FailOn, OutputFormat, Verbosity

__all__ = ["ANALYZE", "build_parser", "parse_options"]

#: The one command that exists today, named where both the parser and the
#: dispatcher can see it.
ANALYZE = "analyze"

_DESCRIPTION = "Verify that documentation still describes the code it documents."

_EPILOG = """\
exit codes:
  0   analysed; nothing reached the failure threshold
  1   analysed; documentation is broken
  2   usage error
  3   configuration error
  4   the target could not be read, or the output could not be written
  70  internal error - a defect in Veritas
  130 interrupted
"""


def build_parser() -> argparse.ArgumentParser:
    """Return the parser for the whole command line."""
    parser = argparse.ArgumentParser(
        prog="veritas",
        description=_DESCRIPTION,
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"veritas {__version__}",
        help="show the version and exit",
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    _add_analyze(commands)
    return parser


def parse_options(argv: Sequence[str]) -> AnalyzeOptions:
    """Return what ``argv`` asked for.

    Raises:
        SystemExit: On a usage error, ``--help`` or ``--version``, as argparse
            does. The entry point turns that into an exit code.
    """
    parsed = build_parser().parse_args(list(argv))
    return AnalyzeOptions(
        path=Path(parsed.path),
        output_format=OutputFormat(parsed.format),
        output=None if parsed.output is None else Path(parsed.output),
        fail_on=FailOn(parsed.fail_on),
        include=tuple(parsed.include or ()),
        verbosity=_verbosity(quiet=parsed.quiet, verbose=parsed.verbose),
    )


def _add_analyze(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Declare ``veritas analyze``."""
    analyze = commands.add_parser(
        ANALYZE,
        help="analyse a repository and report on its documentation",
        description="Analyse the working tree at PATH and report on its documentation.",
    )
    analyze.add_argument("path", metavar="PATH", help="repository root to analyse")
    analyze.add_argument(
        "--format",
        choices=[item.value for item in OutputFormat],
        default=OutputFormat.TEXT.value,
        help="output format (default: %(default)s)",
    )
    analyze.add_argument(
        "--output",
        metavar="FILE",
        default=None,
        help="write the report to FILE instead of standard output",
    )
    analyze.add_argument(
        "--fail-on",
        choices=[item.value for item in FailOn],
        default=FailOn.BROKEN.value,
        help="what makes the process exit non-zero (default: %(default)s)",
    )
    analyze.add_argument(
        "--include",
        metavar="PREFIX",
        action="append",
        default=None,
        help="restrict the analysis to paths under PREFIX; repeatable",
    )
    volume = analyze.add_mutually_exclusive_group()
    volume.add_argument(
        "--quiet",
        action="store_true",
        help="print findings only, and nothing when there are none",
    )
    volume.add_argument(
        "--verbose",
        action="store_true",
        help="print every finding, including the claims nothing could verify",
    )


def _verbosity(*, quiet: bool, verbose: bool) -> Verbosity:
    """Return the verbosity the flags select. They are mutually exclusive."""
    if quiet:
        return Verbosity.QUIET
    if verbose:
        return Verbosity.VERBOSE
    return Verbosity.NORMAL
