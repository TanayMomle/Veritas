"""Prose, tables and routes - the rules with the most to lose."""

from __future__ import annotations

import pytest

from tests.documents import claims_of, read
from veritas.analysis.diagnostics import DiagnosticCode
from veritas.analysis.docs.confidence import MODERATE, STRONG
from veritas.analysis.docs.extractors import MarkdownProseExtractor
from veritas.core.models import ClaimKind

TABLE = """## `Client.fetch`

| Parameter | Default | Description |
| --- | --- | --- |
| `url` |  | Address |
| `timeout` | `30` | Seconds |
"""


@pytest.fixture
def extractor():
    return MarkdownProseExtractor()


def test_the_extractor_is_named_for_logs(extractor):
    assert extractor.name == "markdown-prose"


@pytest.mark.parametrize(
    "sentence",
    [
        "The default `Client.RETRIES` is `3`.",
        "The default value of `Client.RETRIES` is `3`.",
        "`Client.RETRIES` defaults to `3`.",
        "`Client.RETRIES` is `3` by default.",
    ],
)
def test_a_default_sentence_with_both_operands_in_code(extractor, sentence):
    (item,) = read(extractor, sentence).claims
    assert item.claim.kind is ClaimKind.CONSTANT_VALUE
    assert item.claim.subject == "Client.RETRIES"
    assert item.claim.asserted_value == "3"
    assert item.claim.confidence == MODERATE
    assert item.provenance.rule == "markdown.prose-default"


@pytest.mark.parametrize(
    "sentence",
    [
        "The default `timeout` is `30`.",
        "The default timeout is 30 seconds.",
        "The default `Client.RETRIES` is three.",
        "The default `Client.RETRIES` is `about 3`.",
        "Timeouts default to thirty seconds.",
        "The default `str.encoding` is `'utf-8'`.",
    ],
)
def test_sentences_that_claim_nothing(extractor, sentence):
    assert claims_of(extractor, sentence) == ()


def test_an_upper_case_constant_is_enough_without_a_dot(extractor):
    (item,) = read(extractor, "The default `TIMEOUT` is `30`.").claims
    assert item.claim.subject == "TIMEOUT"


def test_a_default_sentence_inside_a_block_quote_is_still_read(extractor):
    (item,) = read(extractor, "> The default `TIMEOUT` is `30`.").claims
    assert item.claim.subject == "TIMEOUT"


def test_a_default_sentence_inside_a_fence_is_not(extractor):
    assert claims_of(extractor, "```\nThe default `TIMEOUT` is `30`.\n```") == ()


def test_a_parameter_table_takes_its_subject_from_the_heading(extractor):
    claims = read(extractor, TABLE).claims
    assert [(item.claim.kind, item.claim.target) for item in claims] == [
        (ClaimKind.PARAMETER_EXISTS, "url"),
        (ClaimKind.PARAMETER_EXISTS, "timeout"),
        (ClaimKind.DEFAULT_VALUE, "timeout"),
    ]
    assert all(item.claim.subject == "Client.fetch" for item in claims)


def test_a_subject_inherited_from_a_heading_costs_one_band(extractor):
    claims = read(extractor, TABLE).claims
    assert all(item.claim.confidence == STRONG for item in claims)
    assert all("subject=heading:1" in item.provenance.evidence for item in claims)


def test_an_empty_default_cell_claims_no_default(extractor):
    targets = [
        item.claim.target
        for item in read(extractor, TABLE).claims
        if item.claim.kind is ClaimKind.DEFAULT_VALUE
    ]
    assert targets == ["timeout"]


def test_a_row_whose_name_is_not_an_identifier_is_skipped(extractor):
    content = TABLE + "| a phrase | `1` | No |\n"
    assert all(item.claim.target != "a phrase" for item in read(extractor, content).claims)


def test_a_table_with_no_subject_is_declined_and_named(extractor):
    content = "## Configuration\n\n| Option | Default |\n| --- | --- |\n| `TIMEOUT` | `30` |\n"
    output = read(extractor, content)
    assert output.claims == ()
    assert output.diagnostics[0].code is DiagnosticCode.CLAIM_SUBJECT_UNKNOWN


def test_a_deeper_heading_does_not_clear_the_subject(extractor):
    content = TABLE + "\n### Notes\n\n| Parameter | Default |\n| --- | --- |\n| `retries` | `3` |\n"
    subjects = {item.claim.subject for item in read(extractor, content).claims}
    assert subjects == {"Client.fetch"}


def test_a_sibling_heading_clears_the_subject(extractor):
    content = TABLE + "\n## Other\n\n| Parameter | Default |\n| --- | --- |\n| `retries` | `3` |\n"
    output = read(extractor, content)
    assert any(
        diagnostic.code is DiagnosticCode.CLAIM_SUBJECT_UNKNOWN
        for diagnostic in output.diagnostics
    )


def test_a_heading_naming_two_symbols_is_too_ambiguous_to_be_a_subject(extractor):
    content = "## `Client.fetch` and `Client.close`\n\n" + TABLE.partition("\n\n")[2]
    assert read(extractor, content).claims == ()


def test_a_table_with_no_parameter_column_is_not_a_parameter_table(extractor):
    content = "## `Client`\n\n| Thing | Other |\n| --- | --- |\n| `url` | `30` |\n"
    assert read(extractor, content).claims == ()


def test_a_route_beside_its_handler_is_claimed(extractor):
    (item,) = read(extractor, "- `POST /v1/users` handled by `mypkg.api.create_user`").claims
    assert item.claim.kind is ClaimKind.ROUTE
    assert item.claim.asserted_value == "POST /v1/users"
    assert item.claim.subject == "mypkg.api.create_user"
    assert item.claim.confidence == STRONG


def test_a_lower_case_method_is_still_a_route(extractor):
    (item,) = read(extractor, "- `post /v1/users` handled by `mypkg.api.create_user`").claims
    assert item.claim.asserted_value == "POST /v1/users"


def test_a_route_with_no_handler_is_declined_and_named(extractor):
    output = read(extractor, "- `GET /v1/users` lists every user")
    assert output.claims == ()
    diagnostic = output.diagnostics[0]
    assert diagnostic.code is DiagnosticCode.CLAIM_SUBJECT_UNKNOWN
    assert diagnostic.subject == "GET /v1/users"


def test_a_route_takes_the_heading_subject_when_no_handler_is_written(extractor):
    content = "## `mypkg.api.create_user`\n\nCall `POST /v1/users` to create one.\n"
    routes = [
        item for item in read(extractor, content).claims if item.claim.kind is ClaimKind.ROUTE
    ]
    assert routes[0].claim.subject == "mypkg.api.create_user"


def test_two_candidate_handlers_are_an_ambiguity_not_a_choice(extractor):
    content = "- `GET /v1/users` see `mypkg.api.list_users` or `mypkg.api.search`"
    output = read(extractor, content)
    assert all(item.claim.kind is not ClaimKind.ROUTE for item in output.claims)
    assert output.diagnostics[0].code is DiagnosticCode.CLAIM_SUBJECT_UNKNOWN


def test_a_route_table_pairs_a_route_cell_with_a_handler_cell(extractor):
    content = (
        "| Method | Handler |\n| --- | --- |\n"
        "| `POST /v1/users` | `mypkg.api.create_user` |\n"
        "| `GET /v1/users` | Lists every user |\n"
    )
    output = read(extractor, content)
    assert [item.claim.asserted_value for item in output.claims] == ["POST /v1/users"]
    assert output.diagnostics[0].subject == "GET /v1/users"


@pytest.mark.parametrize(
    "text", ["`FETCH /v1/users`", "`GET v1/users`", "`GET`", "`POST /x /y`"]
)
def test_what_is_not_a_route(extractor, text):
    content = f"- {text} handled by `mypkg.api.thing`"
    assert all(item.claim.kind is not ClaimKind.ROUTE for item in read(extractor, content).claims)


def test_a_table_with_only_a_header_claims_nothing(extractor):
    content = "## `Client`\n\n| Parameter | Default |\n| --- | --- |\n"
    assert read(extractor, content).claims == ()
