"""The benchmark harness, checked - its behaviour, never its speed.

No test here asserts a duration. A timing assertion on a shared CI runner fails
for reasons that have nothing to do with Veritas, and a suite that cries wolf
gets its benchmark deleted rather than its regression fixed. What is asserted is
everything a result depends on being trustworthy: that the corpus is
reproducible, that the statistics are the ones claimed, and that a report can be
rendered from a run.
"""

from __future__ import annotations

import json

import pytest

from tools.benchmark import __main__ as entry
from tools.benchmark import corpora, report, runner
from tools.benchmark.harness import (
    BenchmarkRun,
    Environment,
    Measurement,
    capture_environment,
    measure,
    measure_peak_memory,
    with_peak_memory,
)


def environment() -> Environment:
    return Environment(
        python_version="3.12.0",
        python_implementation="CPython",
        operating_system="Linux 6.1",
        os_release="6.1",
        machine="x86_64",
        processor="x86_64",
        cpu_count=8,
        veritas_version="1.0.0",
        tree_sitter_version="0.23.0",
        git_commit="abc1234",
        taken_at="2026-08-07T00:00:00+00:00",
    )


class TestCorpus:
    def test_generates_the_requested_number_of_modules(self, tmp_path):
        corpus = corpora.generate(tmp_path, modules=6)
        assert corpus.modules == 6
        assert len(list((tmp_path / "src" / "corpus").glob("module_*.py"))) == 6
        assert len(list((tmp_path / "docs").glob("*.md"))) == 6

    def test_is_byte_identical_across_generations(self, tmp_path):
        first = tmp_path / "first"
        second = tmp_path / "second"
        corpora.generate(first, modules=8, seed=7)
        corpora.generate(second, modules=8, seed=7)
        for path in sorted(first.rglob("*")):
            if path.is_file():
                twin = second / path.relative_to(first)
                assert twin.read_bytes() == path.read_bytes(), path

    def test_a_different_seed_produces_different_bytes(self, tmp_path):
        one = corpora.generate(tmp_path / "one", modules=8, seed=1)
        two = corpora.generate(tmp_path / "two", modules=8, seed=2)
        first = (one.root / "src" / "corpus" / "module_0.py").read_bytes()
        second = (two.root / "src" / "corpus" / "module_0.py").read_bytes()
        assert first != second

    def test_documents_some_modules_incorrectly(self, tmp_path):
        corpus = corpora.generate(tmp_path, modules=8)
        assert 0 < corpus.broken_documents < corpus.documents

    def test_writes_lf_endings_on_every_platform(self, tmp_path):
        corpora.generate(tmp_path, modules=1)
        assert b"\r\n" not in (tmp_path / "docs" / "module_0.md").read_bytes()

    def test_rejects_an_empty_corpus(self, tmp_path):
        with pytest.raises(ValueError, match="at least one module"):
            corpora.generate(tmp_path, modules=0)


class TestMeasure:
    def test_runs_the_workload_once_per_repetition_plus_warmups(self):
        calls = 0

        def work():
            nonlocal calls
            calls += 1
            return {"files_scanned": calls}

        measurement = measure("w", "description", work, repetitions=3, warmups=2)
        assert calls == 5
        assert measurement.repetitions == 3
        assert len(measurement.seconds) == 3

    def test_reports_the_counters_of_the_last_run(self):
        measurement = measure("w", "d", lambda: {"files_scanned": 12}, repetitions=1, warmups=0)
        assert measurement.counters == {"files_scanned": 12}

    def test_rejects_zero_repetitions(self):
        with pytest.raises(ValueError, match="at least one repetition"):
            measure("w", "d", lambda: {}, repetitions=0, warmups=0)

    def test_statistics_are_the_ones_claimed(self):
        measurement = Measurement(
            name="w", description="d", repetitions=5, seconds=(4.0, 1.0, 3.0, 2.0, 5.0)
        )
        assert measurement.fastest == 1.0
        assert measurement.median == 3.0
        assert measurement.slowest == 5.0


class TestMemory:
    def test_reports_a_peak_for_work_that_allocates(self):
        peak = measure_peak_memory(lambda: {"n": len([object() for _ in range(10_000)])})
        assert peak > 0

    def test_is_attached_without_disturbing_the_timings(self):
        measurement = measure("w", "d", lambda: {}, repetitions=1, warmups=0)
        carried = with_peak_memory(measurement, 4096)
        assert carried.peak_bytes == 4096
        assert carried.seconds == measurement.seconds


class TestEnvironment:
    def test_captures_the_machine_it_runs_on(self):
        captured = capture_environment(git_commit="deadbee")
        assert captured.git_commit == "deadbee"
        assert captured.veritas_version
        assert captured.python_version
        assert captured.taken_at.endswith("+00:00")


class TestCommandLine:
    """The argument surface, which is the only part of the entry point a test
    can exercise without running a benchmark."""

    def test_defaults_run_every_workload(self):
        arguments = entry.parse_arguments([])
        assert entry.selected(arguments.workload) == entry.WORKLOADS
        assert arguments.sizes == runner.DEFAULT_SIZES
        assert arguments.output is None

    def test_workloads_are_repeatable_and_deduplicated(self):
        arguments = entry.parse_arguments(["--workload", "self", "--workload", "self"])
        assert entry.selected(arguments.workload) == ("self",)

    def test_all_widens_a_narrowed_selection(self):
        arguments = entry.parse_arguments(["--workload", "self", "--workload", "all"])
        assert entry.selected(arguments.workload) == entry.WORKLOADS

    def test_sizes_are_parsed_into_integers(self):
        assert entry.parse_arguments(["--sizes", "10, 20 ,30"]).sizes == (10, 20, 30)

    @pytest.mark.parametrize(
        "argv",
        [
            ["--sizes", "ten"],
            ["--sizes", "0"],
            ["--repetitions", "0"],
            ["--repetitions", "many"],
            ["--warmups", "-1"],
            ["--workload", "everything"],
        ],
    )
    def test_bad_input_is_a_usage_error_not_a_traceback(self, argv):
        with pytest.raises(SystemExit) as exit_info:
            entry.parse_arguments(argv)
        assert exit_info.value.code == 2

    def test_zero_warmups_is_allowed(self):
        assert entry.parse_arguments(["--warmups", "0"]).warmups == 0


class TestReport:
    def run(self) -> BenchmarkRun:
        measurement = Measurement(
            name="self-scan",
            description="Full scan of the Veritas repository.",
            repetitions=2,
            seconds=(1.5, 1.6),
            counters={"files_scanned": 10, "symbols_indexed": 20, "claims_extracted": 5},
            peak_bytes=8 * 1024 * 1024,
        )
        return BenchmarkRun(
            environment=environment(), measurements=(measurement,), warmups=1, notes=("a note",)
        )

    def test_json_round_trips(self):
        document = json.loads(report.to_json(self.run()))
        assert document["environment"]["veritas_version"] == "1.0.0"
        assert document["measurements"][0]["fastest_seconds"] == 1.5
        assert document["measurements"][0]["counters"]["files_scanned"] == 10

    def test_markdown_records_the_environment_beside_the_numbers(self):
        markdown = report.to_markdown(self.run())
        assert "| Veritas | 1.0.0 |" in markdown
        assert "`abc1234`" in markdown
        assert "1.500 s" in markdown
        assert "8.0 MiB" in markdown
        assert "a note" in markdown

    def test_markdown_is_ascii_so_a_console_can_print_it(self):
        report.to_markdown(self.run()).encode("ascii")

    def test_markdown_says_when_memory_was_not_measured(self):
        run = self.run()
        stripped = BenchmarkRun(
            environment=run.environment,
            measurements=(with_peak_memory(run.measurements[0], 0),),
            warmups=run.warmups,
        )
        unmeasured = Measurement(
            name="x", description="d", repetitions=1, seconds=(0.1,), peak_bytes=None
        )
        assert "0.0 MiB" in report.to_markdown(stripped)
        assert "n/a" in report.to_markdown(
            BenchmarkRun(
                environment=run.environment, measurements=(unmeasured,), warmups=run.warmups
            )
        )
