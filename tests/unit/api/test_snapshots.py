"""Recorded responses over the fixture repository the CLI snapshots also use.

The point of pinning the wire format is the same as the point of pinning the
report: a change to what a consumer receives should fail a diff rather than a
review. And because these come from the same analysis
``tests/fixtures/cli/report.json`` was taken from, a divergence between the two
surfaces shows up here.

Regenerate with ``.venv/Scripts/python -m tests.regenerate_golden``, then read
the diff.
"""

from __future__ import annotations

import pytest

from tests.api import read_snapshot
from tests.snapshots_api import SNAPSHOTS, render_snapshot


@pytest.mark.parametrize("name", sorted(SNAPSHOTS), ids=sorted(SNAPSHOTS))
def test_the_response_matches_its_snapshot(name: str):
    assert render_snapshot(name) == read_snapshot(name)
