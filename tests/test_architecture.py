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


GITHUB_ROOT = SOURCE_ROOT / "adapters" / "github"

#: Engines the GitHub adapter may not reach into. Importing either would let it
#: build a symbol table, run a rule or construct an ``Outcome`` - which is how a
#: forge adapter grows a second, divergent copy of the product.
FORBIDDEN_IN_GITHUB: frozenset[str] = frozenset(
    {
        "veritas.analysis.verification",
        "veritas.analysis.code",
        "veritas.analysis.docs",
    }
)


def github_modules() -> list[Path]:
    """Return every module of the GitHub adapter."""
    return sorted(GITHUB_ROOT.rglob("*.py"))


def imported_modules(path: Path) -> set[str]:
    """Return the fully qualified Veritas modules ``path`` imports from."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def test_the_github_adapter_exists():
    assert github_modules(), "the GitHub adapter was not found; the source root is wrong"


def test_the_github_adapter_never_derives_a_finding():
    """The adapter publishes findings. It may not be able to compute one.

    Every field of every comment is read off a ``Finding`` the engine already
    decided. An adapter that could import the rule engine could decide one
    itself, and the two would disagree on the run where it mattered.
    """
    for path in github_modules():
        reached = imported_modules(path)
        violations = sorted(
            module
            for module in reached
            if any(module == root or module.startswith(f"{root}.") for root in FORBIDDEN_IN_GITHUB)
        )
        assert not violations, (
            f"{path.name} imports {violations}; the GitHub adapter renders findings, "
            f"it does not compute them"
        )


def test_the_github_workflow_runs_the_pipeline_rather_than_the_stages():
    """The workflow must reach the engine through ``AnalysisPipeline.run``.

    Sequencing is the engine's job (``docs/adr/0007-cli-report-surface.md``).
    A workflow that called the indexer, the differ and the engine itself would
    be a second pipeline, and the claim that no consumer re-derives anything
    would quietly become false.
    """
    path = GITHUB_ROOT / "workflow.py"
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))

    assert "veritas.analysis.pipeline" in imported_modules(path), (
        "the workflow does not import the pipeline"
    )
    calls = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "run" in calls, "the workflow never calls AnalysisPipeline.run"
    for stage in ("index", "verify", "diff", "extract"):
        assert stage not in calls, (
            f"the workflow calls .{stage}() directly; stages belong to AnalysisPipeline"
        )
