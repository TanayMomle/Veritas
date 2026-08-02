"""Every claim carries the reason it exists, and only one."""

from __future__ import annotations

import pytest

from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode
from veritas.analysis.docs.claims import ClaimDraft, build
from veritas.analysis.docs.confidence import CERTAIN, STRONG
from veritas.analysis.docs.provenance import (
    ClaimProvenance,
    ExtractedClaim,
    ExtractionOutput,
    ExtractionResult,
    note,
)
from veritas.core.models import AnalysisStats, ClaimKind, SourceLocation
from veritas.shared.errors import DomainValidationError


def draft(
    kind: ClaimKind = ClaimKind.SYMBOL_EXISTS,
    subject: str = "mypkg.Client",
    line: int = 1,
    text: str = "`mypkg.Client`",
) -> ClaimDraft:
    return ClaimDraft(
        kind=kind,
        subject=subject,
        location=SourceLocation.at("README.md", line),
        raw_text=text,
    )


def extracted(
    kind: ClaimKind = ClaimKind.SYMBOL_EXISTS,
    subject: str = "mypkg.Client",
    line: int = 1,
    text: str = "`mypkg.Client`",
) -> ExtractedClaim:
    item = build(
        draft(kind=kind, subject=subject, line=line, text=text),
        rule="markdown.inline-symbol",
        confidence=STRONG,
    )
    assert item is not None
    return item


def test_note_renders_a_key_value_pair():
    assert note("construct", "inline_code") == "construct=inline_code"


def test_rationale_names_the_rule_and_the_evidence():
    provenance = extracted().provenance
    assert provenance.rule in provenance.rationale

    detailed = ClaimProvenance(
        claim_identity=provenance.claim_identity,
        rule="markdown.interface-call",
        confidence=CERTAIN,
        evidence=(note("construct", "fenced_code[python]"),),
    )
    assert detailed.rationale == (
        "Extracted by markdown.interface-call from construct=fenced_code[python]."
    )


def test_rationale_without_evidence_still_names_the_rule():
    provenance = ClaimProvenance(
        claim_identity=("README.md", "symbol_exists", "x", "x"),
        rule="markdown.inline-symbol",
        confidence=STRONG,
    )
    assert provenance.rationale == "Extracted by markdown.inline-symbol."


@pytest.mark.parametrize("rule", ["V001-signature", "Markdown.Rule", "markdown", "markdown."])
def test_rule_names_must_be_dotted_lowercase_slugs(rule):
    with pytest.raises(DomainValidationError, match="dotted lowercase slugs"):
        ClaimProvenance(claim_identity=("a", "b", "c", "d"), rule=rule, confidence=CERTAIN)


def test_confidence_must_be_a_declared_band():
    with pytest.raises(DomainValidationError, match="declared band"):
        ClaimProvenance(claim_identity=("a", "b", "c", "d"), rule="markdown.x", confidence=0.42)


def test_evidence_must_be_machine_readable():
    with pytest.raises(DomainValidationError, match="key=value"):
        ClaimProvenance(
            claim_identity=("a", "b", "c", "d"),
            rule="markdown.x",
            confidence=CERTAIN,
            evidence=("it looked right",),
        )


def test_provenance_must_describe_its_own_claim():
    item = extracted()
    with pytest.raises(DomainValidationError, match="different claim"):
        ExtractedClaim(
            claim=item.claim,
            provenance=ClaimProvenance(
                claim_identity=("other", "b", "c", "d"),
                rule="markdown.inline-symbol",
                confidence=STRONG,
            ),
        )


def test_claim_and_provenance_may_not_disagree_about_confidence():
    item = extracted()
    with pytest.raises(DomainValidationError, match="disagree about confidence"):
        ExtractedClaim(
            claim=item.claim,
            provenance=ClaimProvenance(
                claim_identity=item.claim.identity,
                rule="markdown.inline-symbol",
                confidence=CERTAIN,
            ),
        )


def test_output_of_drops_the_none_a_skipped_claim_yields():
    output = ExtractionOutput.of((extracted(), None))
    assert len(output.claims) == 1


def test_outputs_merge_in_order():
    first = ExtractionOutput.of((extracted(line=1),))
    second = ExtractionOutput.of((extracted(line=2, text="`mypkg.Widget`"),))
    merged = first.merged(second)
    assert [item.claim.location.start_line for item in merged.claims] == [1, 2]


def test_build_indexes_provenance_by_claim():
    result = ExtractionResult.build([ExtractionOutput.of((extracted(),))])
    claim = result.claims.claims[0]
    provenance = result.explain(claim)
    assert provenance is not None
    assert provenance.rule == "markdown.inline-symbol"
    assert len(result) == 1


def test_build_deduplicates_the_same_assertion():
    """Identity excludes the line, so a repeated sentence is one claim."""
    result = ExtractionResult.build(
        [ExtractionOutput.of((extracted(line=1), extracted(line=9)))]
    )
    assert len(result.claims) == 1


def test_build_orders_by_location_then_kind():
    result = ExtractionResult.build(
        [
            ExtractionOutput.of(
                (
                    extracted(line=9, text="`mypkg.Widget`"),
                    extracted(line=2, text="`mypkg.Thing`"),
                )
            )
        ]
    )
    assert [claim.location.start_line for claim in result.claims] == [2, 9]


def test_build_drops_an_existence_claim_a_stronger_claim_implies():
    signature = build(
        ClaimDraft(
            kind=ClaimKind.PARAMETER_EXISTS,
            subject="mypkg.Client",
            location=SourceLocation.at("README.md", 1),
            raw_text="timeout=30",
            target="timeout",
        ),
        rule="markdown.usage-keyword",
        confidence=CERTAIN,
    )
    result = ExtractionResult.build([ExtractionOutput.of((extracted(line=1), signature))])
    assert [claim.kind for claim in result.claims] == [ClaimKind.PARAMETER_EXISTS]


def test_an_existence_claim_on_another_line_survives():
    signature = build(
        ClaimDraft(
            kind=ClaimKind.PARAMETER_EXISTS,
            subject="mypkg.Client",
            location=SourceLocation.at("README.md", 5),
            raw_text="timeout=30",
            target="timeout",
        ),
        rule="markdown.usage-keyword",
        confidence=CERTAIN,
    )
    result = ExtractionResult.build([ExtractionOutput.of((extracted(line=1), signature))])
    assert len(result.claims) == 2


def test_build_counts_the_claims_it_kept():
    stats = AnalysisStats(files_scanned=2, documents_scanned=3, claims_extracted=99)
    result = ExtractionResult.build([ExtractionOutput.of((extracted(),))], stats=stats)
    assert result.stats.claims_extracted == 1
    assert result.stats.documents_scanned == 3
    assert result.stats.files_scanned == 2


def test_build_orders_diagnostics_deterministically():
    late = Diagnostic(
        code=DiagnosticCode.EXAMPLE_UNPARSEABLE,
        message="later",
        location=SourceLocation.at("README.md", 9),
    )
    early = Diagnostic(
        code=DiagnosticCode.EXAMPLE_UNPARSEABLE,
        message="earlier",
        location=SourceLocation.at("README.md", 2),
    )
    result = ExtractionResult.build([ExtractionOutput(diagnostics=(late,))], diagnostics=[early])
    assert [item.message for item in result.diagnostics] == ["earlier", "later"]


def test_explaining_a_foreign_claim_returns_nothing():
    result = ExtractionResult.build([ExtractionOutput.of((extracted(),))])
    stranger = build(draft(line=4, text="`mypkg.Other`"), rule="markdown.x", confidence=CERTAIN)
    assert stranger is not None
    assert result.explain(stranger.claim) is None
