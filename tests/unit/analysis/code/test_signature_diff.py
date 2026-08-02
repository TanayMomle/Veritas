"""Comparing two signatures: the comparison most findings rest on."""

from __future__ import annotations

from tests.factories import make_parameter as parameter
from veritas.analysis.code import diff_signatures
from veritas.core.models import ChangeKind, ParameterKind, Signature

Delta = tuple[ChangeKind, str | None, str | None, str | None]


def signature(*parameters, returns: str | None = None) -> Signature:
    """Return a signature whose parameters are numbered in declaration order."""
    numbered = tuple(
        parameter(
            name=item.name,
            kind=item.kind,
            position=position,
            annotation=item.annotation,
            default=item.default,
        )
        for position, item in enumerate(parameters)
    )
    return Signature(parameters=numbered, return_annotation=returns)


def deltas(base: Signature, head: Signature) -> list[Delta]:
    """Return each change as a comparable tuple."""
    return [
        (change.kind, change.target, change.before, change.after)
        for change in diff_signatures(base, head, qualified_name="mypkg.client.fetch")
    ]


class TestNoChange:
    def test_identical_signatures_produce_nothing(self):
        assert deltas(signature(parameter("url")), signature(parameter("url"))) == []

    def test_an_empty_signature_is_comparable(self):
        assert deltas(signature(), signature()) == []


class TestParameterSet:
    def test_an_added_parameter_is_reported_with_its_declaration(self):
        head = signature(parameter("url"), parameter("timeout", default="30"))
        assert deltas(signature(parameter("url")), head) == [
            (ChangeKind.PARAMETER_ADDED, "timeout", None, "timeout=30")
        ]

    def test_a_removed_parameter_is_reported_with_its_declaration(self):
        base = signature(parameter("url"), parameter("timeout", default="30"))
        assert deltas(base, signature(parameter("url"))) == [
            (ChangeKind.PARAMETER_REMOVED, "timeout", "timeout=30", None)
        ]


class TestRenames:
    def test_one_out_and_one_in_at_the_same_place_is_a_rename(self):
        base = signature(parameter("url"), parameter("timeout", default="30"))
        head = signature(parameter("url"), parameter("timeout_s", default="60"))
        assert deltas(base, head) == [
            (ChangeKind.PARAMETER_RENAMED, "timeout", "timeout", "timeout_s"),
            (ChangeKind.DEFAULT_CHANGED, "timeout_s", "30", "60"),
        ]

    def test_a_rename_is_breaking(self):
        base = signature(parameter("timeout"))
        head = signature(parameter("timeout_s"))
        changes = diff_signatures(base, head, qualified_name="mypkg.client.fetch")
        assert changes[0].is_breaking

    def test_two_renames_at_once_are_not_guessed_at(self):
        # Nothing says which maps to which, so neither is called a rename.
        base = signature(parameter("a"), parameter("b"))
        head = signature(parameter("x"), parameter("y"))
        assert sorted(kind for kind, *_ in deltas(base, head)) == sorted(
            [
                ChangeKind.PARAMETER_REMOVED,
                ChangeKind.PARAMETER_REMOVED,
                ChangeKind.PARAMETER_ADDED,
                ChangeKind.PARAMETER_ADDED,
            ]
        )

    def test_a_move_to_a_different_position_is_not_a_rename(self):
        base = signature(parameter("url"), parameter("timeout"))
        head = signature(parameter("timeout_s"), parameter("url"))
        assert ChangeKind.PARAMETER_RENAMED not in [kind for kind, *_ in deltas(base, head)]

    def test_a_change_of_kind_is_not_a_rename(self):
        base = signature(parameter("timeout"))
        head = signature(parameter("timeout_s", kind=ParameterKind.KEYWORD_ONLY))
        assert ChangeKind.PARAMETER_RENAMED not in [kind for kind, *_ in deltas(base, head)]


class TestAttributes:
    def test_a_changed_default(self):
        base = signature(parameter("timeout", default="30"))
        head = signature(parameter("timeout", default="60"))
        assert deltas(base, head) == [(ChangeKind.DEFAULT_CHANGED, "timeout", "30", "60")]

    def test_a_parameter_becoming_optional(self):
        base = signature(parameter("timeout"))
        head = signature(parameter("timeout", default="30"))
        assert deltas(base, head) == [(ChangeKind.DEFAULT_CHANGED, "timeout", None, "30")]

    def test_a_changed_annotation(self):
        base = signature(parameter("timeout", annotation="int"))
        head = signature(parameter("timeout", annotation="float"))
        assert deltas(base, head) == [(ChangeKind.ANNOTATION_CHANGED, "timeout", "int", "float")]

    def test_a_changed_kind(self):
        base = signature(parameter("timeout"))
        head = signature(parameter("timeout", kind=ParameterKind.KEYWORD_ONLY))
        assert deltas(base, head) == [
            (
                ChangeKind.PARAMETER_KIND_CHANGED,
                "timeout",
                "positional_or_keyword",
                "keyword_only",
            )
        ]

    def test_a_changed_return_type(self):
        base = signature(returns="bytes")
        head = signature(returns="str")
        assert deltas(base, head) == [(ChangeKind.RETURN_TYPE_CHANGED, None, "bytes", "str")]

    def test_an_added_return_type(self):
        assert deltas(signature(), signature(returns="None")) == [
            (ChangeKind.RETURN_TYPE_CHANGED, None, None, "None")
        ]


class TestOrdering:
    def test_swapping_two_positional_parameters_is_a_reordering(self):
        base = signature(parameter("items"), parameter("size"))
        head = signature(parameter("size"), parameter("items"))
        assert deltas(base, head) == [
            (ChangeKind.PARAMETER_REORDERED, None, "items, size", "size, items")
        ]

    def test_reordering_keyword_only_parameters_is_not_a_change(self):
        # A caller passes them by name; the order is not part of the contract,
        # and reporting it would teach reviewers to ignore the ones that are.
        base = signature(
            parameter("width", kind=ParameterKind.KEYWORD_ONLY),
            parameter("height", kind=ParameterKind.KEYWORD_ONLY),
        )
        head = signature(
            parameter("height", kind=ParameterKind.KEYWORD_ONLY),
            parameter("width", kind=ParameterKind.KEYWORD_ONLY),
        )
        assert deltas(base, head) == []

    def test_inserting_a_parameter_is_not_a_reordering(self):
        # Everything after it shifts by one without any relative order changing.
        base = signature(parameter("url"), parameter("timeout"))
        head = signature(parameter("url"), parameter("retries"), parameter("timeout"))
        assert [kind for kind, *_ in deltas(base, head)] == [ChangeKind.PARAMETER_ADDED]

    def test_a_renamed_parameter_is_not_counted_as_moved(self):
        base = signature(parameter("a"), parameter("b"))
        head = signature(parameter("a"), parameter("c"))
        assert ChangeKind.PARAMETER_REORDERED not in [kind for kind, *_ in deltas(base, head)]


class TestAttribution:
    def test_changes_are_attributed_to_the_head_name(self):
        changes = diff_signatures(
            signature(parameter("a")),
            signature(parameter("a", default="1")),
            qualified_name="mypkg.client.fetch",
        )
        assert changes[0].qualified_name == "mypkg.client.fetch"

    def test_a_renamed_symbol_keeps_its_old_name_reachable(self):
        # Documentation still uses it, which is the lookup that has to succeed.
        changes = diff_signatures(
            signature(parameter("a")),
            signature(parameter("a", default="1")),
            qualified_name="mypkg.client.retrieve",
            previous_qualified_name="mypkg.client.fetch",
        )
        assert changes[0].previous_qualified_name == "mypkg.client.fetch"
