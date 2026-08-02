"""Parsing helpers shared by the adapter and engine tests.

Every test that needs real symbols goes through here, so the repository path a
fixture is parsed under is stated once. It matters: qualified names are derived
from the path, and a golden pair only compares if both revisions are read as the
same file.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from veritas.adapters.parsing import PythonAdapter
from veritas.core.models import Symbol, SymbolTable

#: Where fixture sources are pretended to live.
FIXTURE_PATH = "src/kitchen/sink.py"

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "symbols"


def parse(source: str, *, path: str = "src/mypkg/client.py") -> tuple[Symbol, ...]:
    """Return the symbols declared by ``source``."""
    return PythonAdapter().parse(PurePosixPath(path), source)


def table(source: str, *, path: str = "src/mypkg/client.py", revision: str = "head") -> SymbolTable:
    """Return a symbol table over a single source file."""
    return SymbolTable.build(parse(source, path=path), revision=revision)


def fixture_source(name: str) -> str:
    """Return the contents of a fixture module under ``tests/fixtures/symbols``."""
    return (FIXTURE_ROOT / name).read_text(encoding="utf-8")


def fixture_table(name: str, *, revision: str) -> SymbolTable:
    """Return the symbol table for a fixture module, read at ``FIXTURE_PATH``."""
    return table(fixture_source(name), path=FIXTURE_PATH, revision=revision)
