"""Building a claim, or declining to - the "skip rather than invent" rule."""

from __future__ import annotations

import pytest

from veritas.analysis.docs.claims import ClaimDraft, build
from veritas.analysis.docs.confidence import CERTAIN
from veritas.analysis.docs.provenance import ExtractedClaim
from veritas.core.models import ClaimKind, SourceLocation


def make(
    kind: ClaimKind = ClaimKind.SYMBOL_EXISTS,
    subject: str = "mypkg.Client",
    raw_text: str = "`mypkg.Client`",
    target: str | None = None,
) -> ExtractedClaim | None:
    return build(
        ClaimDraft(
            kind=kind,
            subject=subject,
            location=SourceLocation.at("README.md", 3),
            raw_text=raw_text,
            target=target,
        ),
        rule="markdown.inline-symbol",
        confidence=CERTAIN,
    )


def test_a_well_formed_draft_becomes_a_claim():
    item = make()
    assert item is not None
    assert item.claim.subject == "mypkg.Client"
    assert item.claim.confidence == CERTAIN
    assert item.provenance.rule == "markdown.inline-symbol"


@pytest.mark.parametrize("subject", ["--verbose", "0.1.0", "docs/adr", "", "  "])
def test_a_subject_that_is_not_a_symbol_reference_yields_nothing(subject):
    assert make(subject=subject) is None


@pytest.mark.parametrize("target", ["not an identifier", "class", "9lives", ""])
def test_a_target_that_is_not_an_identifier_yields_nothing(target):
    assert make(kind=ClaimKind.PARAMETER_EXISTS, target=target) is None


def test_a_kind_missing_the_field_it_requires_yields_nothing():
    """A DEFAULT_VALUE claim without a value cannot exist, so none is made."""
    assert make(kind=ClaimKind.DEFAULT_VALUE, target="timeout") is None


def test_empty_quoted_text_yields_nothing():
    assert make(raw_text="   ") is None


def test_the_subject_is_normalised_the_way_verification_will_read_it():
    item = make(subject="`self.close()`,")
    assert item is not None
    assert item.claim.subject == "close"


def test_provenance_carries_the_evidence_it_was_given():
    item = build(
        ClaimDraft(
            kind=ClaimKind.SYMBOL_EXISTS,
            subject="mypkg.Client",
            location=SourceLocation.at("README.md", 3),
            raw_text="`mypkg.Client`",
        ),
        rule="markdown.inline-symbol",
        confidence=CERTAIN,
        evidence=("construct=inline_code",),
    )
    assert item is not None
    assert item.provenance.evidence == ("construct=inline_code",)
