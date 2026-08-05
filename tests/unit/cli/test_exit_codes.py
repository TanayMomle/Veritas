"""One test per row of the exit-code table.

The table is a contract with every script that calls Veritas, so each code is
produced here by the path that is supposed to produce it - not asserted from a
constant.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from tests.cli import DEMO_REPOSITORY, frozen_clock, invoke
from veritas import __version__
from veritas.cli.exits import ExitCode
from veritas.cli.main import run
from veritas.shared.errors import (
    ConfigurationError,
    DomainValidationError,
    SourceUnavailableError,
)


def clean_repository(root: Path) -> Path:
    """Write a repository whose documentation is true."""
    module = root / "src" / "demo" / "client.py"
    module.parent.mkdir(parents=True)
    module.write_text('"""A module."""\n\n\nVALUE = 1\n', encoding="utf-8")
    return root


class TestSuccess:
    def test_honest_documentation_exits_zero(self, tmp_path):
        result = invoke("analyze", str(clean_repository(tmp_path)))
        assert result.exit_code is ExitCode.OK

    def test_help_exits_zero(self):
        result = invoke("--help")
        assert result.exit_code is ExitCode.OK
        assert "analyse a repository" in result.stdout

    def test_version_exits_zero_and_prints_the_version(self):
        result = invoke("--version")
        assert result.exit_code is ExitCode.OK
        assert result.stdout.strip() == f"veritas {__version__}"


class TestFindings:
    def test_broken_documentation_exits_one(self):
        result = invoke("analyze", str(DEMO_REPOSITORY))
        assert result.exit_code is ExitCode.FINDINGS

    def test_the_threshold_can_be_lifted(self):
        result = invoke("analyze", str(DEMO_REPOSITORY), "--fail-on", "none")
        assert result.exit_code is ExitCode.OK
        assert "V002-parameter-missing" in result.stdout

    def test_abstentions_alone_never_fail_a_run(self, tmp_path):
        module = tmp_path / "src" / "demo" / "client.py"
        module.parent.mkdir(parents=True)
        module.write_text(
            '"""A module."""\n\n\ndef fetch(**kwargs):\n'
            '    """Fetch.\n\n    Args:\n        url: The address.\n    """\n',
            encoding="utf-8",
        )
        result = invoke("analyze", str(tmp_path), "--verbose")
        assert result.exit_code is ExitCode.OK
        assert "V000-unverifiable" in result.stdout


class TestUsage:
    def test_a_malformed_command_line_exits_two(self):
        result = invoke("analyze", "--format", "xml", ".")
        assert result.exit_code is ExitCode.USAGE
        assert "invalid choice" in result.stderr

    def test_no_command_at_all_exits_two(self):
        assert invoke().exit_code is ExitCode.USAGE


class TestConfiguration:
    def test_an_impossible_setting_exits_three(self, monkeypatch):
        monkeypatch.setenv("VERITAS_LOG_LEVEL", "CHATTY")
        result = invoke("analyze", str(DEMO_REPOSITORY))
        assert result.exit_code is ExitCode.CONFIGURATION
        assert "veritas: error:" in result.stderr

    def test_a_missing_install_extra_exits_three(self, monkeypatch):
        def absent(*_args, **_kwargs):
            raise ConfigurationError(
                "The parsing extra is not installed", extra='pip install "veritas[parsing]"'
            )

        monkeypatch.setattr("veritas.cli.commands.analyze.build_pipeline", absent)
        result = invoke("analyze", str(DEMO_REPOSITORY))
        assert result.exit_code is ExitCode.CONFIGURATION
        assert "parsing extra" in result.stderr


class TestInputOutput:
    def test_a_missing_target_exits_four(self, tmp_path):
        result = invoke("analyze", str(tmp_path / "absent"))
        assert result.exit_code is ExitCode.IO_ERROR
        assert "not an existing directory" in result.stderr

    def test_an_unwritable_destination_exits_four(self, tmp_path, monkeypatch):
        def refuse(*_args, **_kwargs):
            raise PermissionError(13, "Permission denied")

        monkeypatch.setattr("pathlib.Path.write_text", refuse)
        result = invoke(
            "analyze", str(DEMO_REPOSITORY), "--output", str(tmp_path / "report.txt")
        )
        assert result.exit_code is ExitCode.IO_ERROR
        assert "could not be written" in result.stderr

    def test_a_reader_that_stopped_reading_exits_four_not_seventy(self):
        # `veritas analyze . | head` closes the pipe under us. It is ordinary
        # use, and it must not be reported as a defect in Veritas.
        class ClosedPipe(io.StringIO):
            def write(self, _text: str) -> int:
                raise BrokenPipeError(32, "Broken pipe")

        stderr = io.StringIO()
        code = run(
            ["analyze", str(DEMO_REPOSITORY)],
            stdout=ClosedPipe(),
            stderr=stderr,
            clock=frozen_clock,
        )
        assert code is ExitCode.IO_ERROR
        assert "standard output" in stderr.getvalue()

    def test_a_source_failure_mid_run_exits_four(self, monkeypatch):
        def refuse(*_args, **_kwargs):
            raise SourceUnavailableError("The revision vanished", revision="WORKTREE")

        monkeypatch.setattr("veritas.analysis.pipeline.AnalysisPipeline.run", refuse)
        result = invoke("analyze", str(DEMO_REPOSITORY))
        assert result.exit_code is ExitCode.IO_ERROR


class TestDefects:
    def test_an_unexpected_failure_exits_seventy(self, monkeypatch):
        def explode(*_args, **_kwargs):
            raise RuntimeError("the parser caught fire")

        monkeypatch.setattr("veritas.analysis.pipeline.AnalysisPipeline.run", explode)
        result = invoke("analyze", str(DEMO_REPOSITORY))
        assert result.exit_code is ExitCode.INTERNAL
        assert "caught fire" in result.stderr

    def test_a_broken_invariant_exits_seventy_rather_than_one(self, monkeypatch):
        def explode(*_args, **_kwargs):
            raise DomainValidationError("Timestamps must be timezone-aware")

        monkeypatch.setattr("veritas.analysis.pipeline.AnalysisPipeline.run", explode)
        result = invoke("analyze", str(DEMO_REPOSITORY))
        assert result.exit_code is ExitCode.INTERNAL

    def test_an_interrupted_run_exits_one_hundred_and_thirty(self, monkeypatch):
        def interrupt(*_args, **_kwargs):
            raise KeyboardInterrupt

        monkeypatch.setattr("veritas.analysis.pipeline.AnalysisPipeline.run", interrupt)
        result = invoke("analyze", str(DEMO_REPOSITORY))
        assert result.exit_code is ExitCode.INTERRUPTED
        assert result.stderr.strip() == "veritas: interrupted"


class TestTheCodesThemselves:
    @pytest.mark.parametrize(
        ("code", "value"),
        [
            (ExitCode.OK, 0),
            (ExitCode.FINDINGS, 1),
            (ExitCode.USAGE, 2),
            (ExitCode.CONFIGURATION, 3),
            (ExitCode.IO_ERROR, 4),
            (ExitCode.INTERNAL, 70),
            (ExitCode.INTERRUPTED, 130),
        ],
    )
    def test_the_numbers_are_the_published_contract(self, code, value):
        assert int(code) == value
