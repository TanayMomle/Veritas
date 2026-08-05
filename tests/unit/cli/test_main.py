"""The entry point itself: streams, argv, and the installed command.

``run`` is exercised everywhere else in this package. What is left here is the
thin shell around it - the part that reads ``sys.argv``, writes to the process
streams, and is what a shell actually invokes.
"""

from __future__ import annotations

import subprocess
import sys

from tests.cli import DEMO_REPOSITORY
from veritas import __main__ as module_entry
from veritas import __version__
from veritas.cli.exits import ExitCode
from veritas.cli.main import main
from veritas.cli.wiring import build_pipeline
from veritas.shared.config import Settings


class TestTheProcessEntryPoint:
    def test_it_writes_to_the_process_streams(self, capsys):
        assert main(["--version"]) == 0
        assert capsys.readouterr().out.strip() == f"veritas {__version__}"

    def test_argv_defaults_to_the_command_line(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["veritas", "--version"])
        assert main() == 0
        assert __version__ in capsys.readouterr().out

    def test_it_returns_an_integer_a_shell_can_use(self):
        assert main(["analyze", str(DEMO_REPOSITORY), "--quiet"]) == int(ExitCode.FINDINGS)

    def test_the_module_shim_is_importable_without_running(self):
        assert module_entry.__doc__ is not None

    def test_python_dash_m_reaches_the_same_entry_point(self):
        finished = subprocess.run(
            [sys.executable, "-m", "veritas", "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert finished.returncode == 0
        assert finished.stdout.strip() == f"veritas {__version__}"


class TestTheDefaultWiring:
    def test_a_pipeline_without_an_injected_clock_uses_the_real_one(self):
        pipeline = build_pipeline(Settings())
        first = pipeline.clock()
        assert first.tzinfo is not None
        assert pipeline.clock() >= first
