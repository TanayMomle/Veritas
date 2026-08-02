"""The extraction snapshot: the whole adapter, pinned.

Individual tests say what each rule is. This one says that nothing else moved.
Any change to what the adapter extracts - a kind, a location, a parameter, a
digest - fails here first, which is what makes an accidental change impossible
to merge without reading the diff. Regenerate with::

    .venv/Scripts/python -m tests.regenerate_golden
"""

from __future__ import annotations

from tests.golden import read_golden, symbols_json
from tests.parsing import fixture_table
from tests.regenerate_golden import SYMBOLS_SNAPSHOT


class TestGoldenSymbols:
    def test_matches_the_recorded_snapshot(self):
        extracted = symbols_json(fixture_table("kitchen_sink.py", revision="base"))
        assert extracted == list(read_golden(SYMBOLS_SNAPSHOT))

    def test_is_reproducible(self):
        # Determinism is a product requirement, not an implementation detail:
        # the same revision analysed twice must produce the same findings.
        first = fixture_table("kitchen_sink.py", revision="base")
        second = fixture_table("kitchen_sink.py", revision="base")
        assert first.symbols == second.symbols

    def test_covers_every_symbol_kind_the_adapter_can_produce(self):
        # A gap here means a kind is going untested by the snapshot.
        kinds = {symbol.kind.value for symbol in fixture_table("kitchen_sink.py", revision="base")}
        assert kinds == {"module", "class", "function", "method", "constant", "route"}
