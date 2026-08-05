"""The command end to end: a real directory, the real engine, real output.

Nothing here is mocked. These tests are the only ones in the suite that prove
the layers fit together - that a path becomes a symbol table, a docstring becomes
a claim, a claim becomes a finding, and a finding becomes something a person can
read - so they assert on what a user sees rather than on internal shapes.
"""

from __future__ import annotations

import json
from pathlib import Path

from tests.cli import DEMO_REPOSITORY, invoke
from veritas.cli.exits import ExitCode


def clean_repository(root: Path) -> Path:
    """Write a repository whose documentation is true."""
    module = root / "src" / "demo" / "client.py"
    module.parent.mkdir(parents=True)
    module.write_text(
        '"""A module."""\n\n\ndef fetch(url):\n'
        '    """Fetch a resource.\n\n    Args:\n        url: The address.\n    """\n'
        "    return url\n",
        encoding="utf-8",
    )
    return root


class TestTheDefaultView:
    def test_it_reports_what_was_scanned_before_what_was_found(self):
        lines = invoke("analyze", str(DEMO_REPOSITORY)).lines
        assert lines[0].startswith("veritas ")
        assert "Repository" in lines
        assert lines.index("Repository") < lines.index("Findings")

    def test_it_shows_the_break_with_its_citation(self):
        result = invoke("analyze", str(DEMO_REPOSITORY))
        assert "V002-parameter-missing" in result.stdout
        assert "  documented: timeout" in result.stdout
        assert "  actual:     self, url, timeout_s  src/demo/client.py:18-28" in result.stdout

    def test_it_counts_the_abstentions_it_does_not_list(self):
        result = invoke("analyze", str(DEMO_REPOSITORY))
        assert "further findings were not shown; use --verbose" in result.stdout
        assert "V000-unverifiable" not in result.stdout

    def test_it_says_so_when_nothing_was_proven_wrong(self, tmp_path):
        result = invoke("analyze", str(clean_repository(tmp_path)))
        assert "No documentation was proven wrong." in result.stdout
        assert result.exit_code is ExitCode.OK

    def test_it_reports_what_it_could_not_read(self):
        result = invoke("analyze", str(DEMO_REPOSITORY))
        assert "Diagnostics (1)" in result.stdout
        assert "src/demo/broken.py:4 parse_failed" in result.stdout

    def test_the_footer_tallies_every_verdict(self):
        result = invoke("analyze", str(DEMO_REPOSITORY))
        assert result.lines[-1] == "4 broken, 0 stale, 2 unverifiable, 6 consistent in 0.00s"


    def test_an_empty_repository_reports_zeroes_rather_than_silence(self, tmp_path):
        result = invoke("analyze", str(tmp_path))
        assert "  files scanned             0" in result.stdout
        assert "  claims extracted          0" in result.stdout
        assert result.exit_code is ExitCode.OK


class TestVerbose:
    def test_it_lists_the_claims_nothing_could_answer(self):
        result = invoke("analyze", str(DEMO_REPOSITORY), "--verbose")
        assert "V000-unverifiable" in result.stdout
        assert "further findings were not shown" not in result.stdout


class TestQuiet:
    def test_a_clean_run_says_nothing_at_all(self, tmp_path):
        result = invoke("analyze", str(clean_repository(tmp_path)), "--quiet")
        assert result.stdout == ""
        assert result.exit_code is ExitCode.OK

    def test_a_broken_run_prints_findings_and_no_furniture(self):
        result = invoke("analyze", str(DEMO_REPOSITORY), "--quiet")
        assert "V002-parameter-missing" in result.stdout
        assert "Repository" not in result.stdout
        assert "Diagnostics" not in result.stdout

    def test_reduced_coverage_is_still_said_out_loud(self):
        result = invoke("analyze", str(DEMO_REPOSITORY), "--quiet")
        assert result.stderr == (
            "veritas: warning: 1 diagnostic; coverage was reduced. "
            "Re-run without --quiet for detail\n"
        )

    def test_nothing_is_said_when_nothing_was_missed(self, tmp_path):
        result = invoke("analyze", str(clean_repository(tmp_path)), "--quiet")
        assert result.stderr == ""


class TestSelection:
    def test_include_restricts_what_is_read(self):
        result = invoke("analyze", str(DEMO_REPOSITORY), "--include", "docs", "--verbose")
        assert "docs/guide.md" in result.stdout
        assert "src/demo/client.py:23" not in result.stdout

    def test_a_claim_whose_code_was_excluded_abstains_rather_than_breaking(self):
        # The oracle is not there to contradict it, so nothing is proven wrong -
        # which is the whole point of an unresolved reference abstaining.
        result = invoke("analyze", str(DEMO_REPOSITORY), "--include", "docs")
        assert result.exit_code is ExitCode.OK

    def test_include_accumulates(self):
        result = invoke("analyze", str(DEMO_REPOSITORY), "--include", "docs", "--include", "src")
        assert "src/demo/client.py" in result.stdout


class TestDestination:
    def test_output_writes_the_file_and_leaves_stdout_empty(self, tmp_path):
        destination = tmp_path / "report.txt"
        result = invoke("analyze", str(DEMO_REPOSITORY), "--output", str(destination))
        assert result.stdout == ""
        assert "V002-parameter-missing" in destination.read_text(encoding="utf-8")

    def test_the_file_holds_exactly_what_stdout_would_have(self, tmp_path):
        destination = tmp_path / "report.txt"
        invoke("analyze", str(DEMO_REPOSITORY), "--output", str(destination))
        piped = invoke("analyze", str(DEMO_REPOSITORY))
        assert destination.read_text(encoding="utf-8") == piped.stdout

    def test_the_exit_code_is_unaffected_by_where_the_report_went(self, tmp_path):
        destination = tmp_path / "report.txt"
        result = invoke("analyze", str(DEMO_REPOSITORY), "--output", str(destination))
        assert result.exit_code is ExitCode.FINDINGS


class TestStreams:
    def test_json_leaves_standard_output_parseable(self):
        result = invoke("analyze", str(DEMO_REPOSITORY), "--format", "json")
        assert json.loads(result.stdout)["schema_version"] == 1

    def test_nothing_but_the_report_reaches_standard_output(self):
        result = invoke("analyze", str(DEMO_REPOSITORY), "--format", "json", "--verbose")
        document = json.loads(result.stdout)
        assert document["counts"]["by_verdict"]["verified_broken"] == 4
        assert "veritas" not in result.stdout.splitlines()[0]


class TestDeterminism:
    def test_two_runs_over_one_tree_are_identical(self):
        first = invoke("analyze", str(DEMO_REPOSITORY), "--verbose")
        second = invoke("analyze", str(DEMO_REPOSITORY), "--verbose")
        assert first.stdout == second.stdout

    def test_the_size_ceiling_is_honoured_and_explained(self, monkeypatch, tmp_path):
        module = tmp_path / "src" / "demo" / "generated.py"
        module.parent.mkdir(parents=True)
        module.write_text('"""Generated."""\n' + "VALUE = 1\n" * 200, encoding="utf-8")
        monkeypatch.setenv("VERITAS_MAX_FILE_BYTES", "1024")

        result = invoke("analyze", str(tmp_path), "--verbose")
        assert "file_too_large" in result.stdout
        assert "files skipped             1" in result.stdout
