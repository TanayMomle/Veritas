"""One suite, both stores.

The in-memory store exists so a test needs no file and so an unconfigured
deployment still works. Both reasons collapse if it behaves differently from the
real one, so ordering, pagination, deduplication and grouping are asserted
against the two implementations from a single set of tests. A fake that agrees
with its counterpart only by coincidence is a fake that eventually lies.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tests.api import broken, make_outcome, unverifiable
from veritas.adapters.storage import InMemoryOutcomeStore, SqliteOutcomeStore
from veritas.analysis.storage import OutcomeStore, deduplication_key
from veritas.core.models.analysis import AnalysisTarget

START = datetime(2026, 8, 5, 9, 0, tzinfo=UTC)

StoreFactory = Callable[[], OutcomeStore]


@pytest.fixture(params=["memory", "sqlite"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[OutcomeStore]:
    """Yield each store implementation in turn."""
    if request.param == "memory":
        yield InMemoryOutcomeStore()
    else:
        yield SqliteOutcomeStore(tmp_path / "nested" / "veritas.db")


def at(minute: int, *, repository: str = "acme/widgets", head: str = "head"):
    """Return an outcome started ``minute`` minutes after the reference instant."""
    return make_outcome(
        repository=repository,
        head_revision=head,
        started_at=START + timedelta(minutes=minute),
    )


class TestSaveAndGet:
    def test_it_returns_what_it_stored(self, store: OutcomeStore):
        outcome = make_outcome(findings=(broken(), unverifiable()))
        analysis_id = store.save(outcome)
        found = store.get(analysis_id)
        assert found is not None
        assert found.analysis_id == analysis_id
        assert found.outcome == outcome

    def test_an_unknown_identifier_is_not_an_error(self, store: OutcomeStore):
        assert store.get("nothing-is-here") is None

    def test_the_identifier_is_derived_from_the_run(self, store: OutcomeStore):
        outcome = make_outcome()
        assert store.save(outcome) == store.save(outcome)

    def test_two_runs_of_one_target_are_two_analyses(self, store: OutcomeStore):
        first = store.save(at(0))
        second = store.save(at(1))
        assert first != second
        assert store.list_analyses().total == 2

    def test_a_summary_is_derived_rather_than_stored(self, store: OutcomeStore):
        analysis_id = store.save(make_outcome(findings=(broken(), unverifiable())))
        found = store.get(analysis_id)
        assert found is not None
        assert found.summary.finding_count == 2
        assert found.summary.broken_count == 1


class TestDeduplication:
    def test_a_repeated_key_stores_nothing_and_returns_the_first(self, store: OutcomeStore):
        key = deduplication_key(AnalysisTarget(repository="acme/widgets", head_revision="head"))
        first = store.save(at(0), key=key)
        second = store.save(at(5), key=key)
        assert first == second
        assert store.list_analyses().total == 1

    def test_different_keys_are_different_analyses(self, store: OutcomeStore):
        store.save(at(0), key="one")
        store.save(at(1), key="two")
        assert store.list_analyses().total == 2

    def test_a_run_saved_without_a_key_is_never_deduplicated(self, store: OutcomeStore):
        store.save(at(0))
        store.save(at(1))
        assert store.list_analyses().total == 2

    def test_it_finds_an_analysis_by_key(self, store: OutcomeStore):
        analysis_id = store.save(at(0), key="one")
        found = store.find_by_key("one")
        assert found is not None
        assert found.analysis_id == analysis_id

    def test_an_unknown_key_is_not_an_error(self, store: OutcomeStore):
        assert store.find_by_key("never-used") is None

    def test_a_key_collision_never_displaces_the_analysis_that_holds_it(
        self, store: OutcomeStore
    ):
        """The row already there must survive, whichever writer arrives second.

        Replacing on a key conflict would delete an analysis stored under a
        different identifier - a run silently disappearing rather than a request
        being deduplicated.
        """
        first = store.save(at(0), key="shared")
        second = store.save(at(9), key="shared")

        assert second == first
        assert store.get(first) is not None
        assert store.list_analyses().total == 1


class TestListing:
    def test_it_returns_analyses_newest_first(self, store: OutcomeStore):
        for minute in (0, 2, 1):
            store.save(at(minute))
        started = [item.outcome.report.started_at for item in store.list_analyses().items]
        assert started == sorted(started, reverse=True)

    def test_it_counts_the_whole_set_not_the_page(self, store: OutcomeStore):
        for minute in range(5):
            store.save(at(minute))
        page = store.list_analyses(limit=2)
        assert (len(page.items), page.total, page.has_more) == (2, 5, True)

    def test_the_last_page_reports_no_more(self, store: OutcomeStore):
        for minute in range(3):
            store.save(at(minute))
        page = store.list_analyses(limit=2, offset=2)
        assert (len(page.items), page.has_more) == (1, False)

    def test_an_offset_past_the_end_is_empty_rather_than_an_error(self, store: OutcomeStore):
        store.save(at(0))
        page = store.list_analyses(offset=50)
        assert (page.items, page.total) == ((), 1)

    def test_paging_covers_every_analysis_exactly_once(self, store: OutcomeStore):
        for minute in range(5):
            store.save(at(minute))
        seen = [
            item.analysis_id
            for offset in (0, 2, 4)
            for item in store.list_analyses(limit=2, offset=offset).items
        ]
        assert len(seen) == len(set(seen)) == 5

    def test_it_filters_by_repository(self, store: OutcomeStore):
        store.save(at(0, repository="acme/widgets"))
        store.save(at(1, repository="acme/gadgets"))
        page = store.list_analyses(repository="acme/gadgets")
        assert page.total == 1
        assert page.items[0].outcome.report.target.repository == "acme/gadgets"

    def test_it_filters_by_head_revision(self, store: OutcomeStore):
        store.save(at(0, head="abc"))
        store.save(at(1, head="def"))
        page = store.list_analyses(head_revision="abc")
        assert page.total == 1

    def test_a_negative_bound_is_refused_rather_than_reinterpreted(self, store: OutcomeStore):
        store.save(at(0))
        with pytest.raises(Exception, match="not be negative"):
            store.list_analyses(limit=-1)


class TestRepositories:
    def test_it_names_every_repository_once(self, store: OutcomeStore):
        store.save(at(0, repository="acme/widgets"))
        store.save(at(1, repository="acme/widgets"))
        store.save(at(2, repository="acme/gadgets"))
        summaries = store.list_repositories()
        assert [item.repository for item in summaries] == ["acme/gadgets", "acme/widgets"]

    def test_it_counts_the_analyses_of_each(self, store: OutcomeStore):
        store.save(at(0, repository="acme/widgets"))
        store.save(at(1, repository="acme/widgets"))
        summaries = {item.repository: item.analysis_count for item in store.list_repositories()}
        assert summaries == {"acme/widgets": 2}

    def test_the_latest_is_the_newest_not_the_last_written(self, store: OutcomeStore):
        newest = store.save(at(9))
        store.save(at(1))
        assert store.list_repositories()[0].latest.analysis_id == newest

    def test_an_empty_store_names_nothing(self, store: OutcomeStore):
        assert store.list_repositories() == ()
