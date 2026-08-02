"""The comparison snapshot: the whole differ, pinned.

The pair of fixtures beside this snapshot is one plausible pull request. Most of
its edits produce exactly one classified change; two of them - the reordered
keyword-only parameters of ``render`` and the new comment inside ``encode`` -
must produce none, because precision is the product. Regenerate with::

    .venv/Scripts/python -m tests.regenerate_golden
"""

from __future__ import annotations

from tests.golden import changes_json, read_golden
from tests.parsing import fixture_table
from tests.regenerate_golden import CHANGES_SNAPSHOT
from veritas.analysis.code import SemanticDiffer
from veritas.core.models import ChangeKind, ChangeSet

#: Change kinds the fixture pair is not expected to produce. Empty on purpose:
#: every kind in the vocabulary is exercised, and a kind that stops being
#: reachable should fail here rather than be excused here.
UNREPRESENTED: frozenset[ChangeKind] = frozenset()


def golden_changes() -> ChangeSet:
    base = fixture_table("kitchen_sink.py", revision="base")
    head = fixture_table("kitchen_sink_after.py", revision="head")
    return SemanticDiffer().diff(base, head)


class TestGoldenChanges:
    def test_matches_the_recorded_snapshot(self):
        assert changes_json(golden_changes()) == list(read_golden(CHANGES_SNAPSHOT))

    def test_is_reproducible(self):
        assert golden_changes().changes == golden_changes().changes

    def test_exercises_every_change_kind(self):
        # A kind with no case here is a rule nobody has evidence works.
        observed = {change.kind for change in golden_changes()}
        assert observed == set(ChangeKind) - UNREPRESENTED

    def test_the_reordered_keyword_only_parameters_produce_no_change(self):
        assert not golden_changes().for_symbol("kitchen.sink.render")

    def test_the_added_comment_produces_no_change(self):
        assert not golden_changes().for_symbol("kitchen.sink.encode")

    def test_the_renamed_parameter_is_reachable_and_breaking(self):
        # The headline finding: a documented call that is now false.
        changes = golden_changes().for_symbol("kitchen.sink.Client.fetch")
        renamed = [item for item in changes if item.kind is ChangeKind.PARAMETER_RENAMED]
        assert [(item.before, item.after) for item in renamed] == [("timeout", "timeout_s")]
        assert renamed[0].is_breaking
