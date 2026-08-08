"""Analyses kept in a SQLite file, through the standard library.

No ORM, deliberately. The whole persisted shape is one JSON document per run
plus the handful of columns needed to find, order and filter it - an object
mapper has nothing to map and would make the store the first thing in Veritas to
need a migration tool. It is the same argument
``docs/adr/0003-optional-embeddings.md`` §1 makes for the hand-written settings
loader, and it has one consequence worth naming: **persistence needs no install
extra at all.** A CLI user can keep history without a web framework, which is
what makes ``GET /capabilities`` report something other than a constant.

**Columns index, the document is the truth.** ``repository``, ``head_revision``
and ``started_at`` exist so a page can be found without decoding every row;
nothing derived from a finding is stored beside the findings. A counter written
next to the report it counts is a counter that can disagree with it, and a
dashboard whose totals contradict its own detail page is worse than a slow one.

``started_at`` is stored as the UTC ISO-8601 text
:func:`~veritas.analysis.storage.instant_key` produces, so SQLite's ``ORDER BY``
over that column and the in-memory store's ``sorted`` are one ordering rather
than two that usually agree.

Concurrency is what SQLite gives and no more: WAL, so a reader is never blocked
by the writer, and a busy timeout so a second writer waits rather than failing
at once. A connection is opened per operation rather than held, which costs a
file open and buys thread safety without a pool - Veritas targets one writer
(``docs/architecture/overview.md``), and a move to Postgres replaces this file
and nothing above it.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any, Final

from veritas.adapters.storage.codec import decode_outcome, encode_outcome
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.analysis.storage import (
    OutcomeStore,
    Page,
    RepositorySummary,
    StoredAnalysis,
    analysis_id_for,
    instant_key,
)
from veritas.shared.errors import DomainValidationError, StorageError

__all__ = ["SCHEMA_VERSION", "SqliteOutcomeStore"]

#: The table shape. Bumped when a column is added or removed; a file written by
#: a different version is refused rather than migrated, because a store with one
#: table and one writer is cheaper to recreate than to migrate, and a silent
#: half-migration is the failure mode that loses history.
SCHEMA_VERSION: Final = 1

#: How long a second writer waits before giving up, in seconds.
BUSY_TIMEOUT_SECONDS: Final = 5.0

_SCHEMA: Final = """
CREATE TABLE IF NOT EXISTS analyses (
    analysis_id       TEXT PRIMARY KEY,
    repository        TEXT NOT NULL,
    head_revision     TEXT,
    base_revision     TEXT,
    started_at        TEXT NOT NULL,
    deduplication_key TEXT UNIQUE,
    document          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS analyses_by_recency
    ON analyses (repository, started_at DESC, analysis_id DESC);
"""

# Two conflicts, and they mean opposite things. A repeated ``analysis_id`` is the
# same run written twice - the identifier is derived from the target and the
# instant - so the document is replaced and a retry is not an error. A repeated
# ``deduplication_key`` is a *different* run claiming a slot that is taken, and
# the row already there must survive: replacing it would delete an analysis
# stored under another identifier.
_INSERT: Final = (
    "INSERT INTO analyses "
    "(analysis_id, repository, head_revision, base_revision, started_at, "
    "deduplication_key, document) VALUES (?, ?, ?, ?, ?, ?, ?) "
    "ON CONFLICT(analysis_id) DO UPDATE SET document = excluded.document "
    "ON CONFLICT(deduplication_key) DO NOTHING"
)

_SELECT: Final = "SELECT analysis_id, document FROM analyses"

_NEWEST_FIRST: Final = "ORDER BY started_at DESC, analysis_id DESC"


class SqliteOutcomeStore(OutcomeStore):
    """Analyses in a SQLite database on this machine."""

    def __init__(self, path: Path) -> None:
        """Open, and create, the database at ``path``.

        Args:
            path: The database file. Parent directories are created. The
                in-memory form is deliberately unsupported - use
                :class:`~veritas.adapters.storage.memory.InMemoryOutcomeStore`,
                which needs no connection lifetime to keep it alive.

        Raises:
            StorageError: If the database could not be opened or created, or if
                it was written by a different schema version.
        """
        self._path = path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise StorageError(
                "The database directory could not be created",
                path=str(path),
                reason=error.strerror or str(error),
            ) from None
        with self._connect() as connection:
            self._check_schema_version(connection)
            connection.executescript(_SCHEMA)

    @property
    def path(self) -> Path:
        """The database file this store reads and writes."""
        return self._path

    def save(self, outcome: AnalysisOutcome, *, key: str | None = None) -> str:
        report = outcome.report
        analysis_id = analysis_id_for(report.target, report.started_at)
        document = json.dumps(encode_outcome(outcome), ensure_ascii=False, sort_keys=True)
        row = (
            analysis_id,
            report.target.repository,
            report.target.head_revision,
            report.target.base_revision,
            instant_key(report.started_at),
            key,
            document,
        )
        with self._connect() as connection:
            connection.execute(_INSERT, row)
            if key is None:
                return analysis_id
            # The insert above leaves an existing key's row alone, so the answer
            # is whichever analysis holds the key now - this one, or the one that
            # got there first. Reading it back rather than assuming is what makes
            # deduplication correct with two writers: a check-then-insert would
            # let both miss, and `INSERT OR REPLACE` would then delete an
            # analysis stored under a different identifier.
            owner = _one(connection, f"{_SELECT} WHERE deduplication_key = ?", (key,))
        return analysis_id if owner is None else str(owner["analysis_id"])

    def get(self, analysis_id: str) -> StoredAnalysis | None:
        with self._connect() as connection:
            row = _one(connection, f"{_SELECT} WHERE analysis_id = ?", (analysis_id,))
        return None if row is None else _stored(row)

    def find_by_key(self, key: str) -> StoredAnalysis | None:
        with self._connect() as connection:
            row = _one(connection, f"{_SELECT} WHERE deduplication_key = ?", (key,))
        return None if row is None else _stored(row)

    def list_analyses(
        self,
        *,
        repository: str | None = None,
        head_revision: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Page[StoredAnalysis]:
        _check_bounds(limit, offset)
        where, parameters = _filters(repository, head_revision)
        # S608 below: the only thing interpolated into either statement is
        # ``_filters``' fixed clause set, assembled from column names this module
        # owns. Every value a caller supplies is bound.
        counting = f"SELECT COUNT(*) FROM analyses{where}"  # noqa: S608
        listing = f"{_SELECT}{where} {_NEWEST_FIRST} LIMIT ? OFFSET ?"
        with self._connect() as connection:
            total = _count(connection, counting, parameters)
            rows = _all(connection, listing, (*parameters, limit, offset))
        return Page.of([_stored(row) for row in rows], total=total, limit=limit, offset=offset)

    def list_repositories(self) -> tuple[RepositorySummary, ...]:
        # One query for the names and their counts, then one for each
        # repository's newest analysis. That is N+1 queries where N is the
        # number of repositories on the overview page - a number a human reads -
        # and it reuses the same ORDER BY ``list_analyses`` uses instead of
        # reproducing "newest" in a correlated subquery.
        with self._connect() as connection:
            counted = _all(
                connection,
                "SELECT repository, COUNT(*) AS analysis_count FROM analyses "
                "GROUP BY repository ORDER BY repository ASC",
                (),
            )
            latest = {
                str(row["repository"]): _one(
                    connection,
                    f"{_SELECT} WHERE repository = ? {_NEWEST_FIRST} LIMIT 1",
                    (row["repository"],),
                )
                for row in counted
            }
        return tuple(
            RepositorySummary(
                repository=str(row["repository"]),
                analysis_count=int(row["analysis_count"]),
                latest=_stored(_required(latest[str(row["repository"])], str(row["repository"]))),
            )
            for row in counted
        )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a connection, committing on success and closing either way.

        Raises:
            StorageError: If the database could not be opened, or a statement
                failed. Every ``sqlite3`` failure becomes one Veritas error, so
                no caller has to know what backs the store.
        """
        existed = self._path.exists()
        try:
            connection = sqlite3.connect(self._path, timeout=BUSY_TIMEOUT_SECONDS)
        except sqlite3.Error as error:
            raise StorageError(
                "The database could not be opened", path=str(self._path), reason=str(error)
            ) from None
        if not existed:
            _restrict(self._path)
        connection.row_factory = sqlite3.Row
        try:
            with closing(connection):
                # Outside the transaction below: a journal mode cannot change
                # inside one.
                connection.execute("PRAGMA journal_mode=WAL")
                with connection:
                    yield connection
        except sqlite3.Error as error:
            raise StorageError(
                "The database could not be read or written",
                path=str(self._path),
                reason=str(error),
            ) from None

    def _check_schema_version(self, connection: sqlite3.Connection) -> None:
        """Refuse a file this code did not write.

        Raises:
            StorageError: If the file records a different schema version.
        """
        found = _count(connection, "PRAGMA user_version", ())
        if found == 0:
            # Not parameterisable: PRAGMA takes a literal. The value is a
            # module constant, never anything a caller supplies.
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION:d}")
            return
        if found != SCHEMA_VERSION:
            raise StorageError(
                "The database was written by a different schema version",
                path=str(self._path),
                found=found,
                expected=SCHEMA_VERSION,
            )


def _check_bounds(limit: int, offset: int) -> None:
    """Reject a window SQLite would silently reinterpret.

    A negative ``LIMIT`` means *no limit* to SQLite, which would return the whole
    table for what the caller wrote as a bad page.

    Raises:
        DomainValidationError: If either bound is negative.
    """
    if limit < 0 or offset < 0:
        raise DomainValidationError("Page bounds must not be negative", limit=limit, offset=offset)


def _restrict(path: Path) -> None:
    """Narrow a freshly created database to its owner.

    ``sqlite3.connect`` creates the file through the process umask, which on a
    typical host leaves it world-readable. A stored analysis holds documentation
    excerpts and code locations from every repository analysed - not a
    credential, but not something every account on a shared host is entitled to
    read either.

    Applied only on creation, so an operator who has deliberately widened the
    permissions is not overruled on every connection. Failures are ignored:
    Windows does not implement POSIX modes, and a database that opens with the
    wrong permissions is better than one that will not open at all.
    """
    try:
        path.chmod(0o600)
    except OSError:  # pragma: no cover - platform dependent
        return


def _filters(repository: str | None, head_revision: str | None) -> tuple[str, tuple[Any, ...]]:
    """Return the ``WHERE`` clause and its parameters for a listing.

    Only fixed column names are interpolated; every value is bound.
    """
    clauses: list[str] = []
    parameters: list[Any] = []
    if repository is not None:
        clauses.append("repository = ?")
        parameters.append(repository)
    if head_revision is not None:
        clauses.append("head_revision = ?")
        parameters.append(head_revision)
    if not clauses:
        return "", ()
    return f" WHERE {' AND '.join(clauses)}", tuple(parameters)


def _required(row: sqlite3.Row | None, repository: str) -> sqlite3.Row:
    """Return the row a grouped count promised existed.

    Raises:
        StorageError: If it did not - which means the table changed between two
            statements of one transaction, and no answer is better than a
            plausible one.
    """
    if row is None:
        raise StorageError("A counted repository has no analyses", repository=repository)
    return row


def _stored(row: sqlite3.Row) -> StoredAnalysis:
    """Return the analysis a row holds.

    Raises:
        StorageError: If the document is not readable as an outcome.
    """
    try:
        document = json.loads(str(row["document"]))
    except json.JSONDecodeError as error:
        raise StorageError(
            "Stored analysis is not valid JSON",
            analysis_id=str(row["analysis_id"]),
            reason=str(error),
        ) from None
    return StoredAnalysis(analysis_id=str(row["analysis_id"]), outcome=decode_outcome(document))


def _one(
    connection: sqlite3.Connection, statement: str, parameters: Sequence[Any]
) -> sqlite3.Row | None:
    """Return the first row of a query, or ``None``."""
    row: sqlite3.Row | None = connection.execute(statement, tuple(parameters)).fetchone()
    return row


def _all(
    connection: sqlite3.Connection, statement: str, parameters: Sequence[Any]
) -> list[sqlite3.Row]:
    """Return every row of a query."""
    rows: list[sqlite3.Row] = connection.execute(statement, tuple(parameters)).fetchall()
    return rows


def _count(connection: sqlite3.Connection, statement: str, parameters: Sequence[Any]) -> int:
    """Return the single integer a counting query produced."""
    row = _one(connection, statement, parameters)
    return 0 if row is None else int(row[0])
