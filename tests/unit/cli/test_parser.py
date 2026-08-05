"""What the command line means, before anything acts on it."""

from __future__ import annotations

from pathlib import Path

import pytest

from veritas.cli.options import FailOn, OutputFormat, Verbosity
from veritas.cli.parser import parse_options


class TestDefaults:
    def test_a_bare_analyze_asks_for_text_on_standard_output(self):
        options = parse_options(["analyze", "."])
        assert options.path == Path()
        assert options.output_format is OutputFormat.TEXT
        assert options.output is None
        assert options.fail_on is FailOn.BROKEN
        assert options.include == ()
        assert options.verbosity is Verbosity.NORMAL


class TestOptions:
    def test_the_format_is_read(self):
        options = parse_options(["analyze", ".", "--format", "json"])
        assert options.output_format is OutputFormat.JSON

    def test_the_destination_is_a_path(self):
        options = parse_options(["analyze", ".", "--output", "report.json"])
        assert options.output == Path("report.json")

    def test_the_threshold_can_be_lifted(self):
        assert parse_options(["analyze", ".", "--fail-on", "none"]).fail_on is FailOn.NONE

    def test_include_accumulates(self):
        options = parse_options(["analyze", ".", "--include", "src", "--include", "docs"])
        assert options.include == ("src", "docs")

    def test_quiet_and_verbose_select_a_volume(self):
        assert parse_options(["analyze", ".", "--quiet"]).verbosity is Verbosity.QUIET
        assert parse_options(["analyze", ".", "--verbose"]).verbosity is Verbosity.VERBOSE

    def test_verbosity_exposes_itself_as_predicates(self):
        assert parse_options(["analyze", ".", "--quiet"]).is_quiet
        assert parse_options(["analyze", ".", "--verbose"]).is_verbose
        assert not parse_options(["analyze", "."]).is_quiet


class TestRefusals:
    @pytest.mark.parametrize(
        "argv",
        [
            pytest.param([], id="no command"),
            pytest.param(["analyze"], id="no path"),
            pytest.param(["explain", "."], id="unknown command"),
            pytest.param(["analyze", ".", "--format", "xml"], id="unknown format"),
            pytest.param(["analyze", ".", "--fail-on", "stale"], id="unsupported threshold"),
            pytest.param(["analyze", ".", "--quiet", "--verbose"], id="both volumes"),
        ],
    )
    def test_it_refuses_with_the_usage_code(self, argv):
        with pytest.raises(SystemExit) as refused:
            parse_options(argv)
        assert refused.value.code == 2

    def test_version_exits_successfully(self):
        with pytest.raises(SystemExit) as requested:
            parse_options(["--version"])
        assert requested.value.code == 0
