"""Persistence adapters: where an analysis goes when the process ends.

Both implementations satisfy
:class:`~veritas.analysis.storage.OutcomeStore` - the port that exists because
:class:`~veritas.core.ports.reporting.ReportStore` takes a report, and a report
cannot carry the record of what could not be analysed
(``docs/adr/0009-dashboard-and-persistence.md``).

Unusually for this package, **neither needs an install extra**: ``sqlite3`` and
``json`` are standard library, so keeping history costs nothing a bare
``pip install veritas`` does not already have.
"""

from veritas.adapters.storage.codec import DOCUMENT_VERSION, decode_outcome, encode_outcome
from veritas.adapters.storage.memory import InMemoryOutcomeStore
from veritas.adapters.storage.sqlite import SCHEMA_VERSION, SqliteOutcomeStore

__all__ = [
    "DOCUMENT_VERSION",
    "SCHEMA_VERSION",
    "InMemoryOutcomeStore",
    "SqliteOutcomeStore",
    "decode_outcome",
    "encode_outcome",
]
