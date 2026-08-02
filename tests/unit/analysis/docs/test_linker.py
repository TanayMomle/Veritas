"""Linking is metadata: it counts, it never filters and it never scores."""

from __future__ import annotations

from tests.factories import make_symbol
from veritas.analysis.docs.claims import ClaimDraft, build
from veritas.analysis.docs.confidence import CERTAIN
from veritas.analysis.docs.linker import LinkStatus, SymbolLinker
from veritas.core.models import Claim, ClaimKind, SourceLocation, SymbolKind, SymbolTable


def claim(subject: str) -> Claim:
    item = build(
        ClaimDraft(
            kind=ClaimKind.SYMBOL_EXISTS,
            subject=subject,
            location=SourceLocation.at("README.md", 1),
            raw_text=f"`{subject}`",
        ),
        rule="markdown.inline-symbol",
        confidence=CERTAIN,
    )
    assert item is not None
    return item.claim


def linker() -> SymbolLinker:
    return SymbolLinker(
        SymbolTable.build(
            [
                make_symbol("mypkg.client.Client", kind=SymbolKind.CLASS),
                make_symbol("mypkg.client.Client.fetch", kind=SymbolKind.METHOD),
                make_symbol("mypkg.cache.Cache.fetch", kind=SymbolKind.METHOD),
            ]
        )
    )


def test_one_candidate_is_resolved():
    (link,) = linker().link([claim("Client.fetch")])
    assert link.status is LinkStatus.RESOLVED
    assert link.candidates == ("mypkg.client.Client.fetch",)


def test_several_candidates_are_ambiguous_not_a_guess():
    (link,) = linker().link([claim("fetch")])
    assert link.status is LinkStatus.AMBIGUOUS
    assert len(link.candidates) == 2


def test_nothing_matching_is_unknown_and_the_claim_survives():
    """A documented symbol that no longer exists is the finding, not a mistake."""
    (link,) = linker().link([claim("mypkg.gone.Widget")])
    assert link.status is LinkStatus.UNKNOWN
    assert link.candidates == ()


def test_links_are_returned_in_the_order_the_claims_arrived():
    claims = [claim("Client.fetch"), claim("mypkg.gone"), claim("fetch")]
    statuses = [link.status for link in linker().link(claims)]
    assert statuses == [LinkStatus.RESOLVED, LinkStatus.UNKNOWN, LinkStatus.AMBIGUOUS]


def test_the_summary_reports_every_outcome_including_zeroes():
    counts = linker().summary(linker().link([claim("Client.fetch")]))
    assert counts == {
        LinkStatus.RESOLVED: 1,
        LinkStatus.AMBIGUOUS: 0,
        LinkStatus.UNKNOWN: 0,
    }


def test_a_link_carries_the_claim_it_describes():
    subject = claim("Client.fetch")
    (link,) = linker().link([subject])
    assert link.claim_identity == subject.identity
    assert link.subject == "Client.fetch"
