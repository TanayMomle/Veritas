"""Qualified names start at the module, so the module name has to be right."""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from veritas.adapters.parsing.python.modules import module_name


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("src/mypkg/client.py", "mypkg.client"),
        ("mypkg/client.py", "mypkg.client"),
        ("client.py", "client"),
        ("mypkg/__init__.py", "mypkg"),
        ("src/mypkg/__init__.py", "mypkg"),
        ("src/mypkg/sub/__init__.py", "mypkg.sub"),
        # A source root at the top only. A directory called ``src`` deeper in the
        # tree is a real package and part of the import path.
        ("pkg/src/client.py", "pkg.src.client"),
    ],
)
def test_derives_the_name_an_importer_would_write(path, expected):
    assert module_name(PurePosixPath(path)) == expected


def test_source_roots_are_configurable():
    assert module_name(PurePosixPath("lib/mypkg/client.py"), source_roots=frozenset({"lib"})) == (
        "mypkg.client"
    )


def test_nested_source_roots_are_stripped_together():
    roots = frozenset({"src", "python"})
    assert module_name(PurePosixPath("src/python/mypkg/client.py"), source_roots=roots) == (
        "mypkg.client"
    )


def test_a_lone_package_initializer_keeps_its_own_name():
    # Nothing sensible is left to call it; inventing a name would be worse.
    assert module_name(PurePosixPath("src/__init__.py")) == "__init__"


def test_segments_that_are_not_identifiers_are_carried_through_unrepaired():
    # The symbol simply will not resolve, which is the honest outcome. Rewriting
    # the hyphen would produce a name that matches nothing a reader recognises.
    assert module_name(PurePosixPath("my-pkg/client.py")) == "my-pkg.client"
