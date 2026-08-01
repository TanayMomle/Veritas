"""Normalisation is a contract between layers, so it is tested like one."""

from __future__ import annotations

import pytest

from veritas.shared.text import (
    normalize_symbol_reference,
    normalize_whitespace,
    stable_fingerprint,
    truncate,
)


class TestNormalizeWhitespace:
    def test_collapses_runs_and_strips_ends(self):
        assert normalize_whitespace("  Call\n\t`fetch`.  ") == "Call `fetch`."

    def test_empty_input(self):
        assert normalize_whitespace("   \n ") == ""


class TestNormalizeSymbolReference:
    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            ("`client.fetch()`", "client.fetch"),
            ("**Config.timeout**", "Config.timeout"),
            ("@app.route", "app.route"),
            ("self.close(),", "close"),
            ("cls.build", "build"),
            ("fetch", "fetch"),
            ("  mypkg.client.Client.fetch  ", "mypkg.client.Client.fetch"),
            ("results[0]", "results"),
            ("fetch(url, timeout=30)", "fetch"),
            # Leading underscores are part of the name, not decoration.
            ("_private", "_private"),
            ("`__init__`", "__init__"),
            ("Client._connect()", "Client._connect"),
            # Variadic markers fold onto the parameter name.
            ("*args", "args"),
            ("**kwargs", "kwargs"),
        ],
    )
    def test_reduces_documentation_shapes_to_a_dotted_name(self, written, expected):
        assert normalize_symbol_reference(written) == expected

    @pytest.mark.parametrize(
        "written", ["the client object", "", "   ", "!!!", "3.14", "a b", "1abc"]
    )
    def test_returns_empty_for_anything_that_is_not_a_reference(self, written):
        # Callers must treat this as "not a symbol", never as a wildcard match.
        assert normalize_symbol_reference(written) == ""


class TestStableFingerprint:
    def test_is_deterministic(self):
        assert stable_fingerprint(["a", "b"]) == stable_fingerprint(["a", "b"])

    def test_separates_different_groupings_of_the_same_text(self):
        # Without a separator, ("ab", "c") and ("a", "bc") would collide.
        assert stable_fingerprint(["ab", "c"]) != stable_fingerprint(["a", "bc"])

    def test_respects_the_requested_length(self):
        assert len(stable_fingerprint(["a"], length=8)) == 8
        assert len(stable_fingerprint(["a"])) == 16

    @pytest.mark.parametrize("length", [0, 65])
    def test_rejects_an_unusable_length(self, length):
        with pytest.raises(ValueError, match="between 1 and 64"):
            stable_fingerprint(["a"], length=length)

    def test_handles_an_empty_sequence(self):
        assert len(stable_fingerprint([])) == 16


class TestTruncate:
    def test_leaves_short_text_alone(self):
        assert truncate("short", 10) == "short"

    def test_cuts_and_marks_long_text(self):
        assert truncate("abcdefghij", 5) == "ab..."

    def test_boundary_is_exact(self):
        assert truncate("abcde", 5) == "abcde"
        assert len(truncate("abcdef", 5)) == 5

    def test_rejects_a_limit_smaller_than_the_suffix(self):
        with pytest.raises(ValueError, match="room for the suffix"):
            truncate("abcdef", 2)
