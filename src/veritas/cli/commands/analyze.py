"""``veritas analyze`` - the command that runs an analysis.

Four steps and no judgement: build the parts, run the pipeline, render what it
returned, decide whether the result should fail the process. The verdicts, the
severities, the ordering and the fingerprints all arrive already decided; this
module would be wrong to have an opinion about any of them.

The exit code is the one thing decided here, and it is decided from the report:
:attr:`~veritas.core.models.AnalysisReport.broken` holds the findings the symbol
table proved false, and nothing else can fail a run. ``--fail-on none`` reports
without gating, for a pipeline that wants the output and not the veto.
"""

from __future__ import annotations

from pathlib import Path
from typing import IO

from veritas.analysis.pipeline import Clock
from veritas.cli.exits import ExitCode
from veritas.cli.options import AnalyzeOptions, FailOn
from veritas.cli.progress import progress_for
from veritas.cli.render import renderer_for
from veritas.cli.wiring import WORKTREE, build_pipeline, build_provider
from veritas.shared.config import Settings
from veritas.shared.errors import PublishError
from veritas.shared.logging import get_logger

__all__ = ["analyze"]

_LOG = get_logger(__name__)


def analyze(
    options: AnalyzeOptions,
    settings: Settings,
    *,
    stdout: IO[str],
    stderr: IO[str],
    clock: Clock | None = None,
) -> ExitCode:
    """Analyse a repository and report on it.

    Args:
        options: What the invocation asked for.
        settings: Process configuration, for the file-size ceiling.
        stdout: Where the report goes when ``--output`` was not given.
        stderr: Where progress goes.
        clock: Injected time source, so a test can pin the timestamps.

    Raises:
        SourceUnavailableError: If the repository cannot be read.
        ConfigurationError: If an install extra the analysis needs is missing.
        PublishError: If ``--output`` could not be written.
    """
    provider = build_provider(options.path)
    pipeline = build_pipeline(settings, clock=clock)
    _LOG.debug(
        "analysing repository",
        extra={"repository": provider.identifier, "root": str(provider.root)},
    )

    outcome = pipeline.run(
        provider,
        WORKTREE,
        prefixes=options.include,
        observer=progress_for(stderr, quiet=options.is_quiet),
    )
    rendered = renderer_for(options).render(outcome)

    if options.output is None:
        _emit(stdout, rendered)
    else:
        _write(options.output, rendered)
    _warn_of_gaps(stderr, options, len(outcome.diagnostics))

    return _exit_code(broken=len(outcome.report.broken), fail_on=options.fail_on)


def _warn_of_gaps(stderr: IO[str], options: AnalyzeOptions, diagnostics: int) -> None:
    """Say on standard error that coverage was reduced, when nothing else will.

    ``--quiet`` prints findings and nothing else, which on a repository half of
    which failed to parse means printing nothing - and silence is the one thing
    this project exists to stop documentation checking from producing. Standard
    output keeps its contract; the warning goes where warnings go.
    """
    if not options.is_quiet or not diagnostics:
        return
    plural = "" if diagnostics == 1 else "s"
    stderr.write(
        f"veritas: warning: {diagnostics} diagnostic{plural}; coverage was reduced. "
        f"Re-run without --quiet for detail\n"
    )


def _emit(stream: IO[str], rendered: str) -> None:
    """Write the report to a stream.

    Raises:
        PublishError: If the stream rejected it. ``veritas analyze . | head`` is
            ordinary use, and a reader that stopped reading is a delivery
            failure, not a defect in the analysis - which is the difference
            between exit 4 and exit 70.
    """
    try:
        stream.write(rendered)
        stream.flush()
    except OSError as error:
        raise PublishError(
            "The report could not be written to standard output",
            reason=error.strerror or str(error),
        ) from None


def _write(destination: Path, rendered: str) -> None:
    """Write the report to a file.

    Raises:
        PublishError: If the destination could not be written. Delivering a
            report is what :class:`~veritas.shared.errors.PublishError` names,
            and a failure here must not be mistaken for a failed analysis.
    """
    try:
        destination.write_text(rendered, encoding="utf-8", newline="\n")
    except OSError as error:
        raise PublishError(
            "The report could not be written",
            path=str(destination),
            reason=error.strerror or str(error),
        ) from None


def _exit_code(*, broken: int, fail_on: FailOn) -> ExitCode:
    """Return the status this result exits with."""
    if fail_on is FailOn.NONE or broken == 0:
        return ExitCode.OK
    return ExitCode.FINDINGS
