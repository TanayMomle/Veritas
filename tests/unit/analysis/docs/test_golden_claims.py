"""The determinism net for claim extraction.

Two snapshots, and the second matters more. ``kitchen_sink`` pins what every
rule extracts and why; ``near_misses`` pins what none of them extract, and it is
empty on purpose - precision is the product, so the file that must stay empty is
the one that fails loudest when a rule is loosened.

Regenerate with, and then read the diff::

    .venv/Scripts/python -m tests.regenerate_golden
"""

from __future__ import annotations

import pytest

from tests.documents import kitchen_sink_claims, near_miss_claims
from tests.golden import DOCS_GOLDEN_ROOT, claims_json, diagnostics_json, read_golden
from tests.regenerate_golden import (
    CLAIMS_SNAPSHOT,
    EXTRACTION_DIAGNOSTICS_SNAPSHOT,
    NEAR_MISS_SNAPSHOT,
)
from veritas.analysis.docs.confidence import CONFIDENCE_BANDS


@pytest.fixture(scope="module")
def result():
    return kitchen_sink_claims()


def test_claims_match_the_snapshot(result):
    assert claims_json(result) == list(read_golden(CLAIMS_SNAPSHOT, root=DOCS_GOLDEN_ROOT))


def test_diagnostics_match_the_snapshot(result):
    assert diagnostics_json(result) == list(
        read_golden(EXTRACTION_DIAGNOSTICS_SNAPSHOT, root=DOCS_GOLDEN_ROOT)
    )


def test_the_near_miss_corpus_yields_nothing():
    """Every construct in that file looks like a claim. None of them is one."""
    assert claims_json(near_miss_claims()) == []


def test_the_near_miss_snapshot_is_still_empty():
    assert list(read_golden(NEAR_MISS_SNAPSHOT, root=DOCS_GOLDEN_ROOT)) == []


def test_extraction_is_byte_for_byte_reproducible(result):
    assert claims_json(kitchen_sink_claims()) == claims_json(result)


def test_the_snapshot_covers_every_claim_kind_the_rules_can_produce(result):
    assert {claim.kind.value for claim in result.claims} == {
        "constant_value",
        "default_value",
        "parameter_exists",
        "return_type",
        "route",
        "signature",
        "symbol_exists",
        "usage_example",
    }


def test_the_snapshot_covers_both_documentation_shapes(result):
    assert {str(claim.location.path) for claim in result.claims} == {
        "README.md",
        "src/kitchen/documented.py",
    }


def test_every_snapshotted_claim_is_explainable(result):
    for row in claims_json(result):
        assert row["rule"], row
        assert row["confidence"] in CONFIDENCE_BANDS
