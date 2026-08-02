"""Confidence is a band, not a score."""

from __future__ import annotations

import pytest

from veritas.analysis.docs.confidence import (
    CERTAIN,
    CONFIDENCE_BANDS,
    MODERATE,
    STRONG,
    weakened,
)


def test_bands_are_ordered():
    assert CERTAIN > STRONG > MODERATE


def test_every_band_is_a_legal_claim_confidence():
    assert all(0.0 <= band <= 1.0 for band in CONFIDENCE_BANDS)


def test_the_declared_bands_are_the_only_bands():
    assert {CERTAIN, STRONG, MODERATE} == CONFIDENCE_BANDS


@pytest.mark.parametrize(("band", "expected"), [(CERTAIN, STRONG), (STRONG, MODERATE)])
def test_weakening_steps_down_one_band(band, expected):
    assert weakened(band) == expected


def test_the_lowest_band_weakens_to_itself():
    """There is nothing below MODERATE that is still worth extracting."""
    assert weakened(MODERATE) == MODERATE


def test_weakening_an_invented_score_is_rejected():
    with pytest.raises(ValueError, match="not a declared confidence band"):
        weakened(0.42)
