"""Rewrite the golden snapshots from the current implementation.

Run it, then **read the diff**. A snapshot that changes without an intended
change to extraction or comparison is the regression the snapshots exist to
catch, and regenerating without looking turns the net into a rubber stamp::

    .venv/Scripts/python -m tests.regenerate_golden
"""

from __future__ import annotations

import sys

from tests.golden import changes_json, symbols_json, write_golden
from tests.parsing import fixture_table
from veritas.analysis.code import SemanticDiffer

SYMBOLS_SNAPSHOT = "kitchen_sink.symbols.json"
CHANGES_SNAPSHOT = "kitchen_sink.changes.json"


def main() -> int:
    """Regenerate both snapshots and report where they were written."""
    base = fixture_table("kitchen_sink.py", revision="base")
    head = fixture_table("kitchen_sink_after.py", revision="head")

    write_golden(SYMBOLS_SNAPSHOT, symbols_json(base))
    write_golden(CHANGES_SNAPSHOT, changes_json(SemanticDiffer().diff(base, head)))

    sys.stdout.write(f"wrote {SYMBOLS_SNAPSHOT} ({len(base)} symbols)\n")
    sys.stdout.write(f"wrote {CHANGES_SNAPSHOT}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
