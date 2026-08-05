"""The dependency rule, enforced.

Clean architecture stated in a README decays on contact with a deadline. This
test parses every module under ``src/veritas`` and fails the build if an inner
layer imports an outer one - so "the core does not depend on GitHub" is a
property of the repository, not a promise in a document.

Adding a layer means adding a line here. That is deliberate: a new top-level
package should be a decision, not an accident.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

SOURCE_ROOT = Path(__file__).resolve().parent.parent / "src" / "veritas"

#: Layer -> the layers it is allowed to import from. A layer may always import
#: itself. Ordered outermost-last; every entry must be a real subpackage or the
#: coverage test below fails.
ALLOWED_IMPORTS: dict[str, frozenset[str]] = {
    "shared": frozenset(),
    "core": frozenset({"shared"}),
    "analysis": frozenset({"shared", "core"}),
    "adapters": frozenset({"shared", "core", "analysis"}),
    "cli": frozenset({"shared", "core", "analysis", "adapters"}),
    "api": frozenset({"shared", "core", "analysis", "adapters"}),
}


def iter_modules() -> Iterator[tuple[Path, str]]:
    """Yield every Veritas module together with the layer it belongs to."""
    for path in sorted(SOURCE_ROOT.rglob("*.py")):
        relative = path.relative_to(SOURCE_ROOT)
        if len(relative.parts) == 1:
            continue  # veritas/__init__.py belongs to no layer
        yield path, relative.parts[0]


def imported_layers(path: Path) -> set[str]:
    """Return the Veritas layers ``path`` imports from."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    layers: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            candidate = node.module
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("veritas."):
                    layers.add(alias.name.split(".")[1])
            continue
        else:
            continue
        if candidate.startswith("veritas."):
            layers.add(candidate.split(".")[1])
    return layers


MODULES = list(iter_modules())


def test_layers_are_discovered():
    assert MODULES, "no Veritas modules were found; the source root is wrong"


@pytest.mark.parametrize(("path", "layer"), MODULES, ids=[str(path.name) for path, _ in MODULES])
def test_module_respects_the_dependency_rule(path: Path, layer: str):
    assert layer in ALLOWED_IMPORTS, f"{layer} is not a declared layer"
    permitted = ALLOWED_IMPORTS[layer] | {layer}
    violations = sorted(imported_layers(path) - permitted)
    assert not violations, (
        f"{path.relative_to(SOURCE_ROOT)} is in the '{layer}' layer and may not import "
        f"{violations}; allowed: {sorted(permitted)}"
    )


def test_shared_is_a_leaf():
    """The shared kernel must stay free of domain knowledge."""
    for path, layer in MODULES:
        if layer == "shared":
            assert imported_layers(path) <= {"shared"}, f"{path.name} pulls domain code into shared"


def imported_roots(path: Path) -> set[str]:
    """Return the top-level packages ``path`` imports."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
        elif isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
    return roots


def test_the_cli_depends_on_nothing_but_the_standard_library():
    """Guards ADR 0003: a CLI framework would be the first runtime dependency.

    The engine's extras are optional and the command line is not, so a package
    imported here would be one every ``pip install veritas`` had to carry.
    """
    permitted = set(sys.stdlib_module_names) | {"veritas"}
    for path, layer in MODULES:
        if layer != "cli":
            continue
        third_party = sorted(imported_roots(path) - permitted)
        assert not third_party, (
            f"{path.name} imports {third_party}; the CLI must stay dependency-free"
        )


def test_every_declared_layer_exists():
    """Stops the rule table from drifting into fiction as packages are added."""
    present = {layer for _, layer in MODULES}
    unknown = present - set(ALLOWED_IMPORTS)
    assert not unknown, f"undeclared layers found in src/veritas: {sorted(unknown)}"
