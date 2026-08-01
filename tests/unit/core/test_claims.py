"""Claims must be well formed before verification is allowed to trust them."""

from __future__ import annotations

import pytest

from tests.factories import make_claim, make_parameter, make_signature
from veritas.core.models import Claim, ClaimKind, ClaimSet, SourceLocation
from veritas.shared.errors import DomainValidationError


class TestClaimValidation:
    def test_subject_is_normalised_on_construction(self):
        claim = make_claim(subject="`Client.fetch(url)`")
        assert claim.subject == "Client.fetch"

    def test_rejects_a_subject_that_is_not_a_symbol_reference(self):
        with pytest.raises(DomainValidationError):
            make_claim(subject="the client object")

    def test_rejects_an_empty_quotation(self):
        with pytest.raises(DomainValidationError):
            make_claim(raw_text="   ")

    @pytest.mark.parametrize("confidence", [-0.1, 1.1])
    def test_rejects_out_of_range_confidence(self, confidence):
        with pytest.raises(DomainValidationError):
            Claim(
                kind=ClaimKind.SYMBOL_EXISTS,
                subject="mypkg.fetch",
                location=SourceLocation.at("README.md", 1),
                raw_text="see `fetch`",
                confidence=confidence,
            )

    @pytest.mark.parametrize(
        ("kind", "fields"),
        [
            (ClaimKind.SIGNATURE, {"asserted_signature": make_signature(make_parameter("url"))}),
            (ClaimKind.PARAMETER_EXISTS, {"target": "timeout"}),
            (ClaimKind.DEFAULT_VALUE, {"target": "timeout", "asserted_value": "30"}),
            (ClaimKind.RETURN_TYPE, {"asserted_value": "Response"}),
            (ClaimKind.CONSTANT_VALUE, {"asserted_value": "30"}),
            (ClaimKind.ROUTE, {"asserted_value": "POST /v1/users"}),
            (ClaimKind.CLI_FLAG, {"asserted_value": "--verbose"}),
        ],
    )
    def test_each_kind_accepts_its_required_fields(self, kind, fields):
        assert make_claim(kind=kind, **fields).kind is kind

    @pytest.mark.parametrize(
        "kind",
        [
            ClaimKind.SIGNATURE,
            ClaimKind.PARAMETER_EXISTS,
            ClaimKind.DEFAULT_VALUE,
            ClaimKind.RETURN_TYPE,
            ClaimKind.CONSTANT_VALUE,
            ClaimKind.ROUTE,
            ClaimKind.CLI_FLAG,
        ],
    )
    def test_each_kind_rejects_its_missing_fields(self, kind):
        with pytest.raises(DomainValidationError):
            make_claim(kind=kind)

    @pytest.mark.parametrize(
        "kind", [ClaimKind.SYMBOL_EXISTS, ClaimKind.USAGE_EXAMPLE, ClaimKind.PROSE]
    )
    def test_kinds_without_extra_requirements(self, kind):
        assert make_claim(kind=kind).kind is kind


class TestClaimSemantics:
    def test_only_prose_is_non_deterministic(self):
        assert make_claim(
            kind=ClaimKind.SIGNATURE, asserted_signature=make_signature()
        ).is_deterministic
        assert not make_claim(kind=ClaimKind.PROSE).is_deterministic

    def test_identity_excludes_line_numbers(self):
        # Unrelated edits push documentation down the page; that must not create
        # a new finding on the next run.
        first = make_claim(line=42)
        second = make_claim(line=99)
        assert first.identity == second.identity

    def test_identity_ignores_reflowed_whitespace(self):
        assert make_claim(raw_text="Call  `fetch`.").identity == (
            make_claim(raw_text="Call\n`fetch`.").identity
        )

    def test_identity_separates_different_files(self):
        assert make_claim(path="README.md").identity != make_claim(path="docs/api.md").identity

    def test_describe_prefers_the_asserted_signature(self):
        claim = make_claim(
            kind=ClaimKind.SIGNATURE,
            subject="fetch",
            asserted_signature=make_signature(make_parameter("url")),
        )
        assert claim.describe() == "fetch(url)"

    def test_describe_falls_back_to_the_subject(self):
        assert make_claim(subject="mypkg.fetch").describe() == "mypkg.fetch"

    def test_describe_includes_the_target(self):
        claim = make_claim(
            kind=ClaimKind.DEFAULT_VALUE, subject="fetch", target="timeout", asserted_value="30"
        )
        assert claim.describe() == "fetch.timeout = 30"


class TestClaimSet:
    def test_build_orders_by_location(self):
        claims = ClaimSet.build([make_claim(path="b.md", line=1), make_claim(path="a.md", line=5)])
        assert [str(claim.location) for claim in claims] == ["a.md:5", "b.md:1"]

    def test_lookup_by_subject_normalises_the_query(self):
        claims = ClaimSet.build([make_claim(subject="mypkg.fetch")])
        assert len(claims.for_subject("`mypkg.fetch()`")) == 1
        assert claims.for_subject("mypkg.missing") == ()

    def test_partitions_by_kind_and_determinism(self):
        claims = ClaimSet.build(
            [make_claim(kind=ClaimKind.SYMBOL_EXISTS), make_claim(kind=ClaimKind.PROSE)]
        )
        assert len(claims) == 2
        assert len(claims.by_kind(ClaimKind.PROSE)) == 1
        assert len(claims.deterministic) == 1
        assert claims.subjects == frozenset({"mypkg.client.Client.fetch"})

    def test_empty_set_is_constructible(self):
        assert len(ClaimSet()) == 0
