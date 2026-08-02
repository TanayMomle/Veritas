"""Documented calls: interface, usage, and everything not worth claiming."""

from __future__ import annotations

import pytest

from veritas.analysis.docs.calls import (
    DocumentedCall,
    DocumentedImport,
    is_foreign_reference,
    read_snippet,
    strip_doctest_prompts,
)
from veritas.core.models import ParameterKind


def calls(source: str) -> tuple[DocumentedCall, ...]:
    snippet = read_snippet(source)
    assert snippet is not None
    return snippet.calls()


def imports(source: str) -> tuple[DocumentedImport, ...]:
    snippet = read_snippet(source)
    assert snippet is not None
    return snippet.imports()


def test_a_call_whose_positionals_are_all_names_documents_an_interface():
    (call,) = calls("fetch(url, timeout=30)")
    assert call.is_interface_shaped
    assert call.signature is not None
    assert call.signature.names == ("url", "timeout")
    assert call.signature.parameters[0].kind is ParameterKind.POSITIONAL_OR_KEYWORD
    assert call.signature.parameters[1].kind is ParameterKind.KEYWORD_ONLY
    assert call.signature.parameters[1].default == "30"


def test_a_call_with_a_real_value_documents_usage_instead():
    (call,) = calls('fetch("https://example.com", timeout=30)')
    assert not call.is_interface_shaped
    assert [keyword.name for keyword in call.keywords] == ["timeout"]


def test_a_keyword_quotes_its_own_fragment():
    """Two keywords in one call are two assertions; identity is the quoted text."""
    (call,) = calls('fetch("u", verify=False, retries=2)')
    assert [keyword.text for keyword in call.keywords] == ["verify=False", "retries=2"]


@pytest.mark.parametrize(
    "source",
    [
        "fetch(*args)",
        "fetch(**kwargs)",
        "fetch(url, timeout=compute())",
        "fetch(url, timeout=[1])",
        "fetch(timeout, timeout=30)",
    ],
)
def test_shapes_that_cannot_become_a_signature(source):
    call = next(call for call in calls(source) if call.callee == "fetch")
    assert call.signature is None


def test_an_argument_less_call_asserts_no_arity():
    (call,) = calls("close()")
    assert call.signature is None
    assert call.keywords == ()


def test_calls_to_builtins_and_the_standard_library_are_dropped():
    assert calls("print(json.dumps(payload))") == ()


def test_nested_calls_are_each_read():
    found = calls("wrap(client.fetch(url))")
    assert sorted(call.callee for call in found) == ["client.fetch", "wrap"]


def test_calls_are_returned_in_source_order():
    found = calls("a.one(x)\nb.two(y)")
    assert [call.start_line for call in found] == [1, 2]


def test_a_receiver_is_resolved_to_the_class_that_bound_it():
    """`client = Client(...)` then `client.fetch(...)` is how every README reads."""
    found = calls('client = Client("url")\nclient.fetch(url, timeout=30)')
    assert sorted(call.callee for call in found) == ["Client", "Client.fetch"]


def test_a_receiver_bound_twice_is_left_alone():
    found = calls('c = Client("a")\nc = Other("b")\nc.fetch(url)')
    assert "c.fetch" in {call.callee for call in found}


def test_a_receiver_bound_by_a_factory_is_left_alone():
    found = calls("c = get_client()\nc.fetch(url)")
    assert "c.fetch" in {call.callee for call in found}


def test_a_receiver_from_an_unpacking_is_left_alone():
    found = calls("a, b = Client(), Client()\na.fetch(url)")
    assert "a.fetch" in {call.callee for call in found}


def test_imports_name_their_dotted_origin():
    assert [item.name for item in imports("from mypkg.client import Client")] == [
        "mypkg.client.Client"
    ]
    assert [item.name for item in imports("import mypkg.client")] == ["mypkg.client"]


def test_an_aliased_import_still_names_the_origin():
    assert [item.name for item in imports("import mypkg.client as c")] == ["mypkg.client"]


def test_standard_library_imports_are_dropped():
    assert imports("import json\nfrom pathlib import Path") == ()


def test_a_star_import_binds_nothing_a_document_could_refer_to():
    assert imports("from mypkg import *") == ()


def test_a_relative_import_has_no_origin_to_claim():
    assert imports("from . import client") == ()


def test_a_doctest_session_is_unprompted_before_parsing():
    (call,) = calls(">>> client.fetch(url, timeout=30)\n<Response>")
    assert call.callee == "client.fetch"


def test_expected_output_lines_are_dropped_not_parsed():
    stripped = strip_doctest_prompts(">>> x = 1\nnot python at all\n>>> y = 2")
    assert stripped.splitlines() == ["x = 1", "", "y = 2"]


def test_prompt_stripping_preserves_line_numbers():
    (call,) = calls(">>> x = 1\n>>> y = 2\n>>> client.fetch(url)")
    assert call.start_line == 3


def test_a_program_that_merely_mentions_a_prompt_is_left_alone():
    source = 'x = 1\n>>> not a session'
    assert strip_doctest_prompts(source) == source


def test_a_multi_line_call_reports_its_whole_span():
    (call,) = calls("fetch(\n    url,\n    timeout=30,\n)")
    assert (call.start_line, call.end_line) == (1, 4)


@pytest.mark.parametrize("name", ["json.dumps", "str.lower", "print", "os.path.join", "list"])
def test_foreign_references(name):
    assert is_foreign_reference(name)


@pytest.mark.parametrize("name", ["Client.fetch", "mypkg.client", "widgets.api.create"])
def test_references_that_could_be_the_repository(name):
    assert not is_foreign_reference(name)


def test_an_unparseable_snippet_yields_no_snippet():
    assert read_snippet("def (") is None
