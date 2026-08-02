"""Docstring claims, where the subject is known rather than inferred."""

from __future__ import annotations

import pytest

from tests.documents import docstring, markdown
from tests.factories import make_parameter, make_signature, make_symbol
from veritas.analysis.docs.collector import DocumentBinding
from veritas.analysis.docs.confidence import CERTAIN
from veritas.analysis.docs.extractors import DocstringExtractor
from veritas.analysis.docs.provenance import ExtractedClaim, ExtractionOutput
from veritas.core.models import ClaimKind, DocumentKind, Symbol, SymbolKind


@pytest.fixture
def extractor():
    return DocstringExtractor()


def read(
    extractor: DocstringExtractor,
    text: str,
    *,
    symbol: Symbol | None = None,
    offset: int = 0,
) -> ExtractionOutput:
    binding = DocumentBinding(
        document=docstring(text, line_offset=offset),
        symbol=symbol if symbol is not None else make_symbol("mypkg.client.Client.fetch"),
    )
    return extractor.read(binding)


def claims(
    extractor: DocstringExtractor,
    text: str,
    *,
    symbol: Symbol | None = None,
    offset: int = 0,
) -> tuple[ExtractedClaim, ...]:
    return read(extractor, text, symbol=symbol, offset=offset).claims


def test_the_extractor_is_named_for_logs(extractor):
    assert extractor.name == "docstring"


def test_a_document_with_no_symbol_is_not_read(extractor):
    binding = DocumentBinding(document=docstring("Args:\n    url: The address.\n"))
    assert not extractor.supports(binding)
    assert extractor.read(binding).claims == ()


def test_a_markdown_document_is_not_a_docstring(extractor):
    binding = DocumentBinding(document=markdown("Args:\n"), symbol=make_symbol())
    assert not extractor.supports(binding)


def test_a_docstring_kind_with_a_symbol_is_read(extractor):
    binding = DocumentBinding(document=docstring("text"), symbol=make_symbol())
    assert binding.document.kind is DocumentKind.DOCSTRING
    assert extractor.supports(binding)


def test_google_parameters_claim_against_the_attached_symbol(extractor):
    found = claims(extractor, "Fetch.\n\nArgs:\n    url: The address.\n")
    assert [(item.claim.subject, item.claim.target) for item in found] == [
        ("mypkg.client.Client.fetch", "url")
    ]
    assert found[0].claim.confidence == CERTAIN
    assert found[0].provenance.rule == "docstring.google-parameter"


def test_a_documented_default_becomes_its_own_claim(extractor):
    found = claims(extractor, "Fetch.\n\nArgs:\n    timeout: Seconds (default: 30).\n")
    kinds = [(item.claim.kind, item.claim.asserted_value) for item in found]
    assert kinds == [
        (ClaimKind.PARAMETER_EXISTS, None),
        (ClaimKind.DEFAULT_VALUE, "30"),
    ]


def test_numpy_parameters_are_read(extractor):
    text = "Do it.\n\nParameters\n----------\nrows : int\n    How many.\n"
    found = claims(extractor, text)
    assert found[0].provenance.rule == "docstring.numpy-parameter"
    assert found[0].claim.target == "rows"


def test_sphinx_fields_are_read(extractor):
    found = claims(extractor, "Close.\n\n:param force: Force it.\n:rtype: None\n")
    assert [item.provenance.rule for item in found] == [
        "docstring.sphinx-parameter",
        "docstring.return-type",
    ]


def test_a_return_type_is_claimed_when_it_parses_as_one(extractor):
    (item,) = claims(extractor, "Fetch.\n\nReturns:\n    bytes: The body.\n")
    assert item.claim.kind is ClaimKind.RETURN_TYPE
    assert item.claim.asserted_value == "bytes"


def test_a_returns_block_describing_behaviour_claims_nothing(extractor):
    assert claims(extractor, "Fetch.\n\nReturns:\n    Whatever the server sent.\n") == ()


def test_an_opening_signature_line_claims_a_signature(extractor):
    (item,) = claims(extractor, "fetch(url, timeout=30)\n")
    assert item.claim.kind is ClaimKind.SIGNATURE
    assert item.claim.subject == "mypkg.client.Client.fetch"
    assert item.provenance.rule == "docstring.signature-line"


def test_an_opening_line_calling_something_else_is_not_a_signature(extractor):
    found = claims(extractor, "other(url, timeout=30)\n")
    assert all(item.provenance.rule != "docstring.signature-line" for item in found)


def test_an_opening_line_of_prose_is_not_a_signature(extractor):
    assert claims(extractor, "Fetch one resource.\n") == ()


def test_an_example_block_is_read_as_code(extractor):
    text = "Fetch.\n\nExamples:\n    >>> fetch(url, timeout=30)\n    b'ok'\n"
    (item,) = claims(extractor, text)
    assert item.claim.kind is ClaimKind.SIGNATURE
    assert item.provenance.rule == "docstring.interface-call"


def test_an_example_reports_the_line_it_sits_on(extractor):
    text = "Fetch.\n\nExamples:\n    >>> fetch(url, timeout=30)\n"
    (item,) = claims(extractor, text)
    assert item.claim.location.start_line == 4


def test_a_docstring_is_anchored_to_the_file_that_contains_it(extractor):
    text = "Fetch.\n\nArgs:\n    url: The address.\n"
    (item,) = claims(extractor, text, offset=87)
    assert item.claim.location.start_line == 91


def test_a_class_docstring_claims_against_the_class(extractor):
    symbol = make_symbol("mypkg.client.Client", kind=SymbolKind.CLASS)
    (item,) = claims(extractor, "A client.\n\nArgs:\n    base_url: Where.\n", symbol=symbol)
    assert item.claim.subject == "mypkg.client.Client"


def test_a_signature_line_matches_on_the_symbol_name_not_the_receiver(extractor):
    symbol = make_symbol(
        "mypkg.client.Client.fetch",
        signature=make_signature(make_parameter("url")),
    )
    (item,) = claims(extractor, "Client.fetch(url, timeout=30)\n", symbol=symbol)
    assert item.claim.subject == "mypkg.client.Client.fetch"


def test_an_empty_docstring_claims_nothing(extractor):
    assert claims(extractor, "") == ()


def test_prose_alone_claims_nothing(extractor):
    assert claims(extractor, "Fetch one resource from the API.\n\nIt is thread-safe.\n") == ()
