"""Two symbol tables in, classified changes out."""

from __future__ import annotations

from tests.parsing import table
from veritas.analysis.code import SemanticDiffer
from veritas.core.models import ChangeKind, ChangeSet


def diff(base: str, head: str) -> ChangeSet:
    """Return the changes between two revisions of one file."""
    return SemanticDiffer().diff(table(base, revision="base"), table(head, revision="head"))


def kinds(base: str, head: str) -> list[tuple[ChangeKind, str]]:
    """Return ``(kind, qualified name)`` for every change."""
    return [(change.kind, change.qualified_name) for change in diff(base, head)]


class TestSymbolSet:
    def test_a_new_symbol_is_an_addition(self):
        assert kinds("", "def f(): ...") == [
            (ChangeKind.SYMBOL_ADDED, "mypkg.client.f"),
        ]

    def test_a_deleted_symbol_is_a_removal(self):
        assert kinds("def f(): ...", "") == [
            (ChangeKind.SYMBOL_REMOVED, "mypkg.client.f"),
        ]

    def test_a_removal_cites_the_declaration_that_is_gone(self):
        change = diff("def f(): ...", "").changes[0]
        assert change.location is not None
        assert change.before == "mypkg.client.f()"

    def test_a_function_becoming_a_constant_is_a_kind_change(self):
        assert kinds("def flag(): ...", "flag = True") == [
            (ChangeKind.SYMBOL_KIND_CHANGED, "mypkg.client.flag"),
        ]

    def test_a_kind_change_stops_further_comparison(self):
        # There is no signature to compare against a value, and inventing a
        # comparison between them would produce changes nobody can act on.
        assert len(diff("def flag(): ...", "flag = True")) == 1

    def test_identical_revisions_produce_nothing(self):
        source = "class C:\n    def f(self, a=1) -> None:\n        return None\n"
        assert not diff(source, source)


class TestRenames:
    def test_an_unambiguous_rename_is_recognised(self):
        base = "def to_json(v):\n    return dumps(v)\n"
        head = "def serialize(v):\n    return dumps(v)\n"
        assert kinds(base, head) == [(ChangeKind.SYMBOL_RENAMED, "mypkg.client.serialize")]

    def test_a_rename_records_the_name_documentation_still_uses(self):
        base = "def to_json(v):\n    return dumps(v)\n"
        head = "def serialize(v):\n    return dumps(v)\n"
        change = diff(base, head).changes[0]
        assert change.previous_qualified_name == "mypkg.client.to_json"

    def test_a_rename_is_discoverable_under_the_old_name(self):
        # The lookup a stale document forces, and the reason renames are paired
        # at all.
        base = "def to_json(v):\n    return dumps(v)\n"
        head = "def serialize(v):\n    return dumps(v)\n"
        assert diff(base, head).for_symbol("mypkg.client.to_json")

    def test_changes_to_a_renamed_symbol_stay_reachable_under_both_names(self):
        base = "def to_json(v, indent=2):\n    return dumps(v)\n"
        head = "def serialize(v, indent=4):\n    return dumps(v)\n"
        found = {change.kind for change in diff(base, head).for_symbol("mypkg.client.to_json")}
        assert found == {ChangeKind.SYMBOL_RENAMED, ChangeKind.DEFAULT_CHANGED}

    def test_two_identical_bodies_are_never_paired(self):
        # Nothing distinguishes the candidates, and a confident finding derived
        # from the wrong one is worse than no finding.
        base = "def a():\n    return 1\n\ndef b():\n    return 1\n"
        head = "def c():\n    return 1\n\ndef d():\n    return 1\n"
        assert sorted(kind for kind, _ in kinds(base, head)) == sorted(
            [
                ChangeKind.SYMBOL_ADDED,
                ChangeKind.SYMBOL_ADDED,
                ChangeKind.SYMBOL_REMOVED,
                ChangeKind.SYMBOL_REMOVED,
            ]
        )

    def test_a_rename_across_scopes_is_not_paired(self):
        base = "def f():\n    return 1\n"
        head = "class C:\n    def f(self):\n        return 1\n"
        assert ChangeKind.SYMBOL_RENAMED not in [kind for kind, _ in kinds(base, head)]

    def test_a_renamed_class_is_reported_as_a_removal_and_an_addition(self):
        # A documented limit: classes carry no body hash, so there is nothing to
        # pair them on. Weaker information, but not wrong information.
        assert sorted(kind for kind, _ in kinds("class A: ...", "class B: ...")) == sorted(
            [ChangeKind.SYMBOL_ADDED, ChangeKind.SYMBOL_REMOVED]
        )

    def test_a_rename_that_also_changes_the_body_is_not_paired(self):
        base = "def a():\n    return 1\n"
        head = "def b():\n    return 2\n"
        assert ChangeKind.SYMBOL_RENAMED not in [kind for kind, _ in kinds(base, head)]


class TestSymbolAttributes:
    def test_a_changed_signature_is_reported_against_the_symbol(self):
        assert kinds("def f(a=1): ...", "def f(a=2): ...") == [
            (ChangeKind.DEFAULT_CHANGED, "mypkg.client.f"),
        ]

    def test_a_changed_constant_value(self):
        change = diff("TIMEOUT = 30", "TIMEOUT = 60").changes[0]
        assert (change.kind, change.before, change.after) == (
            ChangeKind.CONSTANT_VALUE_CHANGED,
            "30",
            "60",
        )

    def test_a_constant_gaining_a_value(self):
        assert kinds("TIMEOUT: int", "TIMEOUT: int = 30") == [
            (ChangeKind.CONSTANT_VALUE_CHANGED, "mypkg.client.TIMEOUT"),
        ]

    def test_a_changed_docstring(self):
        base = 'def f():\n    """One."""\n'
        head = 'def f():\n    """Two."""\n'
        assert kinds(base, head) == [(ChangeKind.DOCSTRING_CHANGED, "mypkg.client.f")]

    def test_a_docstring_change_carries_no_text(self):
        # Both revisions are already in the caller's hands as symbol tables.
        base = 'def f():\n    """One."""\n'
        head = 'def f():\n    """Two."""\n'
        change = diff(base, head).changes[0]
        assert (change.before, change.after) == (None, None)

    def test_a_changed_body(self):
        assert kinds("def f():\n    return 1\n", "def f():\n    return 2\n") == [
            (ChangeKind.BODY_CHANGED, "mypkg.client.f"),
        ]

    def test_a_body_change_is_not_breaking(self):
        # It cannot invalidate a documented call; it is the trigger for
        # re-reading prose about behaviour.
        assert not diff("def f():\n    return 1\n", "def f():\n    return 2\n").breaking

    def test_a_comment_is_not_a_body_change(self):
        base = "def f():\n    return 1\n"
        head = "def f():\n    # explain\n    return 1\n"
        assert not diff(base, head)

    def test_reformatting_is_not_a_change(self):
        base = "def f(a, b):\n    return [a, b]\n"
        head = "def f(\n    a,\n    b\n):\n    return [\n        a,\n        b\n    ]\n"
        assert not diff(base, head)

    def test_a_docstring_edit_and_a_signature_change_are_both_reported(self):
        base = 'def f(a=1):\n    """One."""\n'
        head = 'def f(a=2):\n    """Two."""\n'
        assert sorted(kind for kind, _ in kinds(base, head)) == sorted(
            [ChangeKind.DEFAULT_CHANGED, ChangeKind.DOCSTRING_CHANGED]
        )


class TestRoutes:
    def test_a_dropped_method_removes_that_route_alone(self):
        base = '@app.route("/x", methods=["GET", "POST"])\ndef f(): ...\n'
        head = '@app.route("/x", methods=["GET"])\ndef f(): ...\n'
        assert kinds(base, head) == [
            (ChangeKind.SYMBOL_REMOVED, "mypkg.client.f[POST /x]"),
        ]

    def test_a_handler_signature_change_reaches_its_route(self):
        base = '@app.get("/x")\ndef f(limit=10): ...\n'
        head = '@app.get("/x")\ndef f(limit=25): ...\n'
        assert kinds(base, head) == [
            (ChangeKind.DEFAULT_CHANGED, "mypkg.client.f"),
            (ChangeKind.DEFAULT_CHANGED, "mypkg.client.f[GET /x]"),
        ]


class TestChangeSet:
    def test_carries_both_revisions(self):
        changes = diff("x = 1", "x = 2")
        assert (changes.base_revision, changes.head_revision) == ("base", "head")

    def test_is_ordered_deterministically(self):
        base = "def b(a=1): ...\ndef a(a=1): ...\n"
        head = "def b(a=2): ...\ndef a(a=2): ...\n"
        assert [change.qualified_name for change in diff(base, head)] == [
            "mypkg.client.a",
            "mypkg.client.b",
        ]

    def test_the_same_comparison_twice_gives_the_same_answer(self):
        base = "class C:\n    def f(self, a=1): ...\n"
        head = "class C:\n    def f(self, b=2): ...\n"
        assert diff(base, head).changes == diff(base, head).changes

    def test_comparing_a_revision_with_itself_is_empty(self):
        empty = SemanticDiffer().diff(table("x = 1"), table("x = 1"))
        assert not empty
