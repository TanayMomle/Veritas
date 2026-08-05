"""What only the SQLite store can be asked: files, schemas and corruption."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests.api import broken, make_outcome
from veritas.adapters.storage.sqlite import SCHEMA_VERSION, SqliteOutcomeStore
from veritas.shared.errors import StorageError

START = datetime(2026, 8, 5, 9, 0, tzinfo=UTC)


class TestFile:
    def test_it_creates_the_database_and_its_directory(self, tmp_path: Path):
        store = SqliteOutcomeStore(tmp_path / "a" / "b" / "veritas.db")
        assert store.path.is_file()

    def test_it_survives_the_process_that_wrote_it(self, tmp_path: Path):
        path = tmp_path / "veritas.db"
        analysis_id = SqliteOutcomeStore(path).save(make_outcome(findings=(broken(),)))
        reopened = SqliteOutcomeStore(path)
        found = reopened.get(analysis_id)
        assert found is not None
        assert found.findings[0].rule_id == "V001-signature-mismatch"

    def test_reopening_does_not_lose_analyses(self, tmp_path: Path):
        path = tmp_path / "veritas.db"
        first = SqliteOutcomeStore(path)
        first.save(make_outcome(started_at=START))
        SqliteOutcomeStore(path).save(make_outcome(started_at=START + timedelta(minutes=1)))
        assert SqliteOutcomeStore(path).list_analyses().total == 2

    def test_it_records_its_schema_version(self, tmp_path: Path):
        path = tmp_path / "veritas.db"
        SqliteOutcomeStore(path)
        with closing(sqlite3.connect(path)) as connection, connection:
            assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION

    def test_it_refuses_a_file_written_by_another_schema(self, tmp_path: Path):
        path = tmp_path / "veritas.db"
        SqliteOutcomeStore(path)
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1:d}")
        with pytest.raises(StorageError, match="different schema version"):
            SqliteOutcomeStore(path)

    def test_it_reports_a_directory_it_cannot_create(self, tmp_path: Path):
        blocker = tmp_path / "blocked"
        blocker.write_text("not a directory", encoding="utf-8")
        with pytest.raises(StorageError, match="directory could not be created"):
            SqliteOutcomeStore(blocker / "veritas.db")


class TestCorruption:
    def test_it_reports_a_row_that_is_not_json(self, tmp_path: Path):
        path = tmp_path / "veritas.db"
        store = SqliteOutcomeStore(path)
        analysis_id = store.save(make_outcome())
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute(
                "UPDATE analyses SET document = ? WHERE analysis_id = ?",
                ("{not json", analysis_id),
            )
        with pytest.raises(StorageError, match="not valid JSON"):
            store.get(analysis_id)

    def test_it_reports_a_row_that_is_json_but_not_an_outcome(self, tmp_path: Path):
        path = tmp_path / "veritas.db"
        store = SqliteOutcomeStore(path)
        analysis_id = store.save(make_outcome())
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute(
                "UPDATE analyses SET document = ? WHERE analysis_id = ?",
                ('{"document_version": 99}', analysis_id),
            )
        with pytest.raises(StorageError, match="different codec"):
            store.get(analysis_id)


class TestIndexing:
    def test_it_orders_by_the_normalised_instant(self, tmp_path: Path):
        """Ordering is over UTC text, so an offset cannot reorder history."""
        store = SqliteOutcomeStore(tmp_path / "veritas.db")
        later = datetime(2026, 8, 5, 9, 0, tzinfo=UTC)
        earlier_elsewhere = datetime(
            2026, 8, 5, 13, 0, tzinfo=timezone(timedelta(hours=5, minutes=30))
        )
        store.save(make_outcome(started_at=later, head_revision="later"))
        store.save(make_outcome(started_at=earlier_elsewhere, head_revision="earlier"))
        revisions = [
            item.outcome.report.target.head_revision for item in store.list_analyses().items
        ]
        assert revisions == ["later", "earlier"]
