"""Rendering the dashboard's recorded responses.

Kept apart from :mod:`tests.api` so the regenerator and the test that reads the
snapshots share one definition of what each one is. Every response comes from the
same analysis the CLI snapshots are taken from, over the same fixture repository,
through the real application - so a snapshot that moves means the wire format
moved, and a snapshot that disagrees with ``tests/fixtures/cli/report.json``
means the two surfaces disagree about a run.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from functools import lru_cache
from typing import Any, Final

from fastapi.testclient import TestClient

from tests.api import client, demo_outcome
from veritas.adapters.storage import InMemoryOutcomeStore

CAPABILITIES_SNAPSHOT: Final = "capabilities.json"
REPOSITORIES_SNAPSHOT: Final = "repositories.json"
ANALYSES_SNAPSHOT: Final = "analyses.json"
ANALYSIS_SNAPSHOT: Final = "analysis.json"
FINDINGS_SNAPSHOT: Final = "findings.json"
FINDING_SNAPSHOT: Final = "finding.json"
STATISTICS_SNAPSHOT: Final = "statistics.json"


@lru_cache(maxsize=1)
def _fixture() -> tuple[TestClient, str, str]:
    """Return a client over one stored analysis, its id, and one finding's id.

    Cached because every snapshot below needs it and the analysis is real: a
    fresh one per response would run the whole engine seven times over.
    """
    store = InMemoryOutcomeStore()
    analysis_id = store.save(demo_outcome())
    stored = store.get(analysis_id)
    assert stored is not None, "the fixture analysis was not readable"
    assert stored.findings, "the fixture repository produced no findings"
    return client(store), analysis_id, f"{analysis_id}:{stored.findings[0].fingerprint}"


def _get(path: str, **params: str) -> dict[str, Any]:
    """Return the body of a successful request, or fail loudly."""
    api, _, _ = _fixture()
    response = api.get(path, params=params)
    if response.status_code != 200:  # pragma: no cover - a broken snapshot, not a branch
        raise AssertionError(f"{path} returned {response.status_code}: {response.text}")
    body: dict[str, Any] = response.json()
    return body


def _capabilities() -> dict[str, Any]:
    return _get("/api/capabilities")


def _repositories() -> dict[str, Any]:
    return _get("/api/repositories")


def _analyses() -> dict[str, Any]:
    return _get("/api/analyses")


def _analysis() -> dict[str, Any]:
    _, analysis_id, _ = _fixture()
    return _get(f"/api/analysis/{analysis_id}")


def _findings() -> dict[str, Any]:
    _, analysis_id, _ = _fixture()
    return _get("/api/findings", analysis_id=analysis_id)


def _finding() -> dict[str, Any]:
    _, _, identifier = _fixture()
    return _get(f"/api/finding/{identifier}")


def _statistics() -> dict[str, Any]:
    return _get("/api/statistics")


#: Every recorded response, by the file it is written to.
SNAPSHOTS: Final[dict[str, Callable[[], dict[str, Any]]]] = {
    CAPABILITIES_SNAPSHOT: _capabilities,
    REPOSITORIES_SNAPSHOT: _repositories,
    ANALYSES_SNAPSHOT: _analyses,
    ANALYSIS_SNAPSHOT: _analysis,
    FINDINGS_SNAPSHOT: _findings,
    FINDING_SNAPSHOT: _finding,
    STATISTICS_SNAPSHOT: _statistics,
}


def render_snapshot(name: str) -> str:
    """Return one recorded response as it is written to disk."""
    document = json.dumps(SNAPSHOTS[name](), indent=2, ensure_ascii=False, sort_keys=True)
    return f"{document}\n"
