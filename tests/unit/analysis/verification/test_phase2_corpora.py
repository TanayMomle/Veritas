"""The phase 2 corpora, run through the engine they were extracted for.

``kitchen_sink`` exercises every extraction rule, and it does so against a README
that documents a package called ``widgets`` while the repository declares one
called ``kitchen``. That mismatch is not a flaw in the fixture - it is the exact
shape of the false positive phase 2 handed downstream (``docs/progress.md``, debt
item 8), and running it here is how the answer stays answered.

``near_misses`` extracts nothing at all, so verification over it must produce
nothing at all. A finding appearing here would mean a claim appeared there.
"""

from __future__ import annotations

from tests.documents import (
    MARKDOWN_PATH,
    MODULE_PATH,
    NEAR_MISS_MODULE_PATH,
    NEAR_MISS_PATH,
    fixture_source,
    run_pipeline,
    symbols_for,
)
from tests.verification import engine
from veritas.analysis.verification import VerificationResult
from veritas.core.models import AnalysisContext, ClaimKind, Verdict


def context_for(files: dict[str, str]) -> AnalysisContext:
    """Return a full-scan context over a phase 2 fixture repository."""
    return AnalysisContext(
        symbols=symbols_for(files), claims=run_pipeline(files).claims
    )


def kitchen_sink() -> VerificationResult:
    return engine().verify(
        context_for(
            {
                MARKDOWN_PATH: fixture_source("kitchen_sink.md"),
                MODULE_PATH: fixture_source("documented.py"),
            }
        )
    )


class TestKitchenSink:
    def test_every_claim_is_answered_exactly_once(self):
        result = kitchen_sink()
        identities = [finding.claim.identity for finding in result]
        assert len(identities) == len(set(identities))
        assert len(result) == 39

    def test_a_reference_to_a_package_the_repository_never_declared_never_breaks(self):
        for finding in kitchen_sink():
            if finding.claim.subject.startswith("widgets."):
                assert finding.verdict is Verdict.UNVERIFIABLE
                assert "not a package this repository declares" in finding.message

    def test_no_break_rests_on_a_reference_that_resolved_to_nothing(self):
        for finding in kitchen_sink().broken:
            assert finding.evidence
            assert "matches no indexed symbol" not in finding.message

    def test_a_full_scan_still_proves_what_head_state_alone_shows(self):
        # `headers` is documented on `Client.fetch(self, url, timeout=30)`, which
        # declares no such parameter and no `**kwargs`. No diff is involved.
        broken = {
            (finding.claim.kind, finding.claim.target) for finding in kitchen_sink().broken
        }
        assert (ClaimKind.PARAMETER_EXISTS, "headers") in broken

    def test_a_full_scan_carries_no_semantic_changes(self):
        assert all(finding.changes == () for finding in kitchen_sink())


class TestNearMisses:
    def test_a_corpus_that_claims_nothing_is_verified_as_nothing(self):
        result = engine().verify(
            context_for(
                {
                    NEAR_MISS_PATH: fixture_source("near_misses.md"),
                    NEAR_MISS_MODULE_PATH: fixture_source("near_misses.py"),
                }
            )
        )
        assert len(result) == 0
