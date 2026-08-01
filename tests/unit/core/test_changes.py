"""Semantic change is the vocabulary verification rules match on."""

from __future__ import annotations

import pytest

from veritas.core.models import ChangeKind, ChangeSet, SemanticChange
from veritas.shared.errors import DomainValidationError

BREAKING = [
    ChangeKind.SYMBOL_REMOVED,
    ChangeKind.SYMBOL_RENAMED,
    ChangeKind.SYMBOL_KIND_CHANGED,
    ChangeKind.PARAMETER_REMOVED,
    ChangeKind.PARAMETER_RENAMED,
    ChangeKind.PARAMETER_REORDERED,
    ChangeKind.PARAMETER_KIND_CHANGED,
]

NON_BREAKING = [
    ChangeKind.SYMBOL_ADDED,
    ChangeKind.PARAMETER_ADDED,
    ChangeKind.DEFAULT_CHANGED,
    ChangeKind.ANNOTATION_CHANGED,
    ChangeKind.RETURN_TYPE_CHANGED,
    ChangeKind.CONSTANT_VALUE_CHANGED,
    ChangeKind.BODY_CHANGED,
    ChangeKind.DOCSTRING_CHANGED,
]


def change(kind: ChangeKind, name: str = "mypkg.fetch", **kwargs: object) -> SemanticChange:
    if kind is ChangeKind.SYMBOL_RENAMED:
        kwargs.setdefault("previous_qualified_name", "mypkg.old_fetch")
    return SemanticChange(kind=kind, qualified_name=name, **kwargs)  # type: ignore[arg-type]


class TestSemanticChange:
    def test_every_kind_is_classified_exactly_once(self):
        assert set(BREAKING) | set(NON_BREAKING) == set(ChangeKind)
        assert not set(BREAKING) & set(NON_BREAKING)

    @pytest.mark.parametrize("kind", BREAKING)
    def test_breaking_kinds(self, kind):
        assert change(kind).is_breaking

    @pytest.mark.parametrize("kind", NON_BREAKING)
    def test_non_breaking_kinds(self, kind):
        assert not change(kind).is_breaking

    def test_interface_changes_include_more_than_breaking_ones(self):
        assert change(ChangeKind.DEFAULT_CHANGED).affects_interface
        assert change(ChangeKind.PARAMETER_REMOVED).affects_interface
        assert not change(ChangeKind.BODY_CHANGED).affects_interface

    def test_a_rename_must_record_the_previous_name(self):
        with pytest.raises(DomainValidationError):
            SemanticChange(kind=ChangeKind.SYMBOL_RENAMED, qualified_name="mypkg.fetch")

    def test_must_name_a_symbol(self):
        with pytest.raises(DomainValidationError):
            SemanticChange(kind=ChangeKind.BODY_CHANGED, qualified_name="   ")

    def test_describe_renders_a_transition(self):
        described = change(
            ChangeKind.DEFAULT_CHANGED, target="timeout", before="30", after="60"
        ).describe()
        assert described == "default_changed: mypkg.fetch.timeout (30 -> 60)"

    def test_describe_handles_a_one_sided_change(self):
        assert change(ChangeKind.SYMBOL_REMOVED).describe() == "symbol_removed: mypkg.fetch"

    def test_describe_handles_an_addition(self):
        described = change(ChangeKind.PARAMETER_ADDED, target="retries", after="3").describe()
        assert described == "parameter_added: mypkg.fetch.retries (3)"


class TestChangeSet:
    def test_empty_set_is_falsey(self):
        assert not ChangeSet()
        assert len(ChangeSet()) == 0

    def test_build_orders_deterministically(self):
        changes = ChangeSet.build(
            [
                change(ChangeKind.PARAMETER_REMOVED, "mypkg.z"),
                change(ChangeKind.BODY_CHANGED, "mypkg.a"),
            ]
        )
        assert [item.qualified_name for item in changes] == ["mypkg.a", "mypkg.z"]

    def test_lookup_by_symbol(self):
        changes = ChangeSet.build([change(ChangeKind.BODY_CHANGED, "mypkg.fetch")])
        assert len(changes.for_symbol("mypkg.fetch")) == 1
        assert changes.for_symbol("mypkg.other") == ()

    def test_a_rename_is_discoverable_under_the_name_the_docs_still_use(self):
        # Documentation references the old name; that is exactly the lookup that
        # has to succeed for the finding to be produced at all.
        changes = ChangeSet.build([change(ChangeKind.SYMBOL_RENAMED, "mypkg.fetch")])
        assert len(changes.for_symbol("mypkg.old_fetch")) == 1
        assert len(changes.for_symbol("mypkg.fetch")) == 1
        assert changes.affected_symbols == frozenset({"mypkg.fetch", "mypkg.old_fetch"})

    def test_breaking_filters_the_set(self):
        changes = ChangeSet.build(
            [
                change(ChangeKind.BODY_CHANGED, "mypkg.a"),
                change(ChangeKind.PARAMETER_REMOVED, "mypkg.b"),
            ]
        )
        assert [item.qualified_name for item in changes.breaking] == ["mypkg.b"]

    def test_revisions_are_carried(self):
        changes = ChangeSet.build([], base_revision="aaa", head_revision="bbb")
        assert (changes.base_revision, changes.head_revision) == ("aaa", "bbb")
