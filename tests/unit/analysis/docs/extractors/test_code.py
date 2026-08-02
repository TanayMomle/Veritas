"""What documented code claims - and what a backticked word does not."""

from __future__ import annotations

import pytest

from tests.documents import claims_of, markdown, read
from veritas.analysis.diagnostics import DiagnosticCode
from veritas.analysis.docs.confidence import CERTAIN, STRONG
from veritas.analysis.docs.extractors import MarkdownCodeExtractor
from veritas.core.models import ClaimKind, DocumentKind


@pytest.fixture
def extractor():
    return MarkdownCodeExtractor()


def fence(body: str, info: str = "python") -> str:
    return f"```{info}\n{body}\n```"


def test_the_port_is_implemented_as_written(extractor):
    """`extract` is the domain contract; `read` is the richer engine answer."""
    document = markdown("The `Client.fetch` method.")
    assert extractor.extract(document) == tuple(
        item.claim for item in extractor.read(document).claims
    )
    assert extractor.supports(document)
    assert extractor.supported_kinds == frozenset({DocumentKind.MARKDOWN})
    assert extractor.name == "markdown-code"


def test_an_import_claims_the_symbol_it_names(extractor):
    (item,) = read(extractor, fence("from mypkg.client import Client")).claims
    assert item.claim.kind is ClaimKind.SYMBOL_EXISTS
    assert item.claim.subject == "mypkg.client.Client"
    assert item.claim.confidence == CERTAIN
    assert item.provenance.rule == "markdown.fenced-import"


def test_an_interface_shaped_call_claims_a_signature(extractor):
    (item,) = read(extractor, fence("fetch(url, timeout=30)")).claims
    assert item.claim.kind is ClaimKind.SIGNATURE
    assert item.claim.asserted_signature is not None
    assert item.claim.describe() == "fetch(url, timeout=30)"
    assert item.provenance.rule == "markdown.interface-call"


def test_a_signature_claim_does_not_also_claim_its_own_parameters(extractor):
    """One assertion, one claim: two rules on one line is two comments."""
    kinds = {item.claim.kind for item in read(extractor, fence("fetch(url, timeout=30)")).claims}
    assert kinds == {ClaimKind.SIGNATURE}


def test_a_usage_shaped_call_claims_usage_and_its_keywords(extractor):
    claims = read(extractor, fence('fetch("https://x", verify=False, retries=2)')).claims
    assert [item.claim.kind for item in claims] == [
        ClaimKind.USAGE_EXAMPLE,
        ClaimKind.PARAMETER_EXISTS,
        ClaimKind.PARAMETER_EXISTS,
    ]
    assert [item.claim.target for item in claims[1:]] == ["verify", "retries"]


def test_each_keyword_quotes_its_own_fragment(extractor):
    """Otherwise both keywords share an identity and one is deduplicated away."""
    claims = read(extractor, fence('fetch("https://x", verify=False, retries=2)')).claims
    assert [item.claim.raw_text for item in claims[1:]] == ["verify=False", "retries=2"]


def test_a_receiver_is_resolved_to_the_class_the_snippet_bound_it_to(extractor):
    body = 'client = Client("https://x")\nclient.fetch(url, timeout=30)'
    subjects = {item.claim.subject for item in read(extractor, fence(body)).claims}
    assert "Client.fetch" in subjects


def test_locations_point_into_the_fence_not_at_it(extractor):
    (item,) = read(extractor, f"# Title\n\n{fence('fetch(url, timeout=30)')}").claims
    assert item.claim.location.start_line == 4


def test_a_multi_line_call_spans_its_own_lines(extractor):
    (item,) = read(extractor, fence("fetch(\n    url,\n    timeout=30,\n)")).claims
    assert (item.claim.location.start_line, item.claim.location.end_line) == (2, 5)


def test_an_unparseable_example_is_a_gap_that_is_named(extractor):
    output = read(extractor, fence("def ("))
    assert output.claims == ()
    assert output.diagnostics[0].code is DiagnosticCode.EXAMPLE_UNPARSEABLE


@pytest.mark.parametrize("info", ["bash", "text", "", "json"])
def test_only_python_fences_are_read(extractor, info):
    assert read(extractor, fence("fetch(url, timeout=30)", info=info)).claims == ()


def test_a_doctest_fence_is_read_as_code(extractor):
    (item,) = read(extractor, fence(">>> fetch(url, timeout=30)", info="pycon")).claims
    assert item.claim.kind is ClaimKind.SIGNATURE


def test_a_dotted_span_claims_the_symbol_it_names(extractor):
    (item,) = read(extractor, "The `Client.fetch` method.").claims
    assert item.claim.kind is ClaimKind.SYMBOL_EXISTS
    assert item.claim.confidence == STRONG
    assert item.provenance.evidence == ("construct=inline_code", "shape=dotted_name")


def test_a_called_span_claims_existence_not_an_arity(extractor):
    """`close()` in prose names a method; it does not say it takes no arguments."""
    (item,) = read(extractor, "Call `close()` when done.").claims
    assert item.claim.kind is ClaimKind.SYMBOL_EXISTS
    assert item.claim.subject == "close"


def test_a_span_that_calls_with_arguments_is_read_as_a_call(extractor):
    (item,) = read(extractor, "Call `fetch(url, timeout=30)` to fetch.").claims
    assert item.claim.kind is ClaimKind.SIGNATURE


@pytest.mark.parametrize(
    "content",
    [
        "Set it to `true` or `false`.",
        "Pass `--verbose` for more output.",
        "The `timeout` is in seconds.",
        "Version `0.1.0` is current.",
        "See `README.md` and `pyproject.toml`.",
        "Install `widgets[parsing]`.",
        "Call `str.lower()` on it.",
        "Use `json.dumps(payload)`.",
        "Run `print(value)`.",
        "Read `docs/adr/0001.md`.",
        "An expression like `a + b` is not a reference.",
    ],
)
def test_backticks_alone_claim_nothing(extractor, content):
    assert claims_of(extractor, content) == ()


def test_a_span_holding_two_calls_is_an_expression_not_a_reference(extractor):
    assert read(extractor, "Try `wrap(fetch(url))`.").claims == ()


def test_an_empty_document_claims_nothing(extractor):
    assert read(extractor, "").claims == ()
