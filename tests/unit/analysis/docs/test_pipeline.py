"""Composition: documents in, one ordered, explained claim set out."""

from __future__ import annotations

from tests.documents import build_pipeline, docstring, extract, markdown, run_pipeline
from tests.factories import make_symbol
from veritas.analysis.docs import (
    ClaimPipeline,
    DocstringExtractor,
    DocumentBinding,
    DocumentCollector,
    MarkdownCodeExtractor,
    MarkdownProseExtractor,
    MarkdownSource,
)
from veritas.analysis.docs.confidence import CONFIDENCE_BANDS

README = """# widgets

Call `Client.fetch(url, timeout=30)` to fetch one.

The default `Client.RETRIES` is `3`.
"""

MODULE = '''"""The module."""


class Client:
    """A client.

    Args:
        base_url: Where the API lives.
    """
'''


def test_a_repository_becomes_claims_with_evidence():
    result = run_pipeline({"README.md": README, "src/widgets/client.py": MODULE})
    assert len(result.claims) > 0
    assert all(result.explain(claim) is not None for claim in result.claims)


def test_every_claim_has_exactly_one_provenance_record():
    result = run_pipeline({"README.md": README, "src/widgets/client.py": MODULE})
    assert len(result.provenance) == len(result.claims)
    identities = {item.claim_identity for item in result.provenance}
    assert identities == {claim.identity for claim in result.claims}


def test_extraction_is_reproducible():
    files = {"README.md": README, "src/widgets/client.py": MODULE}
    first, second = run_pipeline(files), run_pipeline(files)
    assert [claim.identity for claim in first.claims] == [
        claim.identity for claim in second.claims
    ]
    assert [item.rationale for item in first.provenance] == [
        item.rationale for item in second.provenance
    ]


def test_claims_are_ordered_by_location():
    result = run_pipeline({"README.md": README})
    keys = [claim.location.sort_key for claim in result.claims]
    assert keys == sorted(keys)


def test_every_confidence_is_a_declared_band():
    result = run_pipeline({"README.md": README, "src/widgets/client.py": MODULE})
    assert {claim.confidence for claim in result.claims} <= CONFIDENCE_BANDS


def test_every_claim_points_inside_the_document_that_made_it():
    result = run_pipeline({"README.md": README, "src/widgets/client.py": MODULE})
    lines = {"README.md": README.count("\n") + 1, "src/widgets/client.py": MODULE.count("\n") + 1}
    for claim in result.claims:
        assert 1 <= claim.location.start_line <= lines[str(claim.location.path)]
        assert claim.location.end_line >= claim.location.start_line


def test_the_stats_carry_both_halves_of_the_run():
    result = run_pipeline({"README.md": README, "src/widgets/client.py": MODULE})
    assert result.stats.files_scanned == 2
    assert result.stats.documents_scanned == 3
    assert result.stats.claims_extracted == len(result.claims)


def test_extracting_without_a_repository_is_the_seam_a_test_uses():
    result = extract([DocumentBinding(document=markdown(README))])
    assert len(result.claims) > 0
    assert result.stats.documents_scanned == 1


def test_a_pipeline_with_no_extractors_claims_nothing():
    pipeline = ClaimPipeline(collector=DocumentCollector.of(MarkdownSource()))
    assert len(pipeline.extract([DocumentBinding(document=markdown(README))])) == 0


def test_docstrings_are_left_unread_when_no_extractor_is_given():
    pipeline = ClaimPipeline(
        collector=DocumentCollector.of(MarkdownSource()),
        extractors=(MarkdownCodeExtractor(), MarkdownProseExtractor()),
    )
    binding = DocumentBinding(
        document=docstring("Args:\n    url: The address.\n"), symbol=make_symbol()
    )
    assert len(pipeline.extract([binding])) == 0


def test_the_docstring_extractor_reads_only_bound_documents():
    pipeline = build_pipeline()
    assert isinstance(pipeline.docstrings, DocstringExtractor)
    unbound = DocumentBinding(document=docstring("Args:\n    url: The address.\n"))
    assert len(pipeline.extract([unbound])) == 0


def test_diagnostics_from_both_stages_reach_the_result():
    files = {
        "README.md": "```python\ndef (\n```\n",
        "src/widgets/broken.py": "def (",
    }
    result = run_pipeline(files)
    codes = {diagnostic.code.value for diagnostic in result.diagnostics}
    assert codes == {"example_unparseable", "parse_failed"}
