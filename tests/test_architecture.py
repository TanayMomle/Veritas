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


API_ROOT = SOURCE_ROOT / "api"

#: The same engines the GitHub adapter may not reach into, for the same reason.
#: The dashboard is the second surface that renders findings, and a surface that
#: could compute one would eventually disagree with the first on the run where it
#: mattered.
FORBIDDEN_IN_API: frozenset[str] = FORBIDDEN_IN_GITHUB


def api_modules() -> list[Path]:
    """Return every module of the dashboard API."""
    return sorted(API_ROOT.rglob("*.py"))


def test_the_api_exists():
    assert api_modules(), "the dashboard API was not found; the source root is wrong"


@pytest.mark.parametrize("path", api_modules(), ids=[path.name for path in api_modules()])
def test_the_api_never_derives_a_finding(path: Path):
    """The dashboard renders findings. It may not be able to compute one.

    Every field of every response is read off a model the engine already
    decided. Importing the rule engine would make a second opinion possible,
    which is the whole failure this rule exists to prevent.
    """
    violations = sorted(
        module
        for module in imported_modules(path)
        if any(module == root or module.startswith(f"{root}.") for root in FORBIDDEN_IN_API)
    )
    assert not violations, (
        f"{path.name} imports {violations}; the dashboard renders findings, "
        f"it does not compute them"
    )


def test_the_api_runs_the_pipeline_rather_than_the_stages():
    """The service must reach the engine through ``AnalysisPipeline.run``.

    Sequencing belongs to the engine (``docs/adr/0007-cli-report-surface.md``).
    A dashboard that indexed, diffed and verified for itself would be a third
    pipeline, and "no consumer re-derives anything" would quietly become false.
    """
    path = API_ROOT / "service.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    assert "veritas.analysis.pipeline" in imported_modules(path), (
        "the analysis service does not import the pipeline"
    )
    calls = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "run" in calls, "the analysis service never calls AnalysisPipeline.run"
    for stage in ("index", "verify", "diff", "extract"):
        assert stage not in calls, (
            f"the analysis service calls .{stage}() directly; stages belong to AnalysisPipeline"
        )


#: The response models that describe a finding, a run or a repository. Every one
#: of them is a projection of a domain model, so exactly one module may build
#: one - otherwise a router could quietly add a field no model carries, and no
#: test would notice.
PROJECTED_SCHEMAS: frozenset[str] = frozenset(
    {
        "AnalysisDetailOut",
        "AnalysisSummaryOut",
        "ChangeOut",
        "ClaimOut",
        "CountsOut",
        "DiagnosticOut",
        "EvidenceOut",
        "FindingOut",
        "FindingRowOut",
        "LocationOut",
        "ParameterOut",
        "RepositoryOut",
        "SignatureOut",
        "StatsOut",
        "SuggestedFixOut",
        "TargetOut",
    }
)


def constructed_names(path: Path) -> set[str]:
    """Return the plain class names ``path`` calls as constructors."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }


def test_only_the_mapping_module_projects_a_domain_model():
    """One file turns models into responses, so "nothing is computed" is checkable.

    ``veritas/api/mapping.py`` is the whole of it: one DTO field per model
    attribute, no branch that decides anything. A router that assembled a
    response itself could add a derived count or a re-ranked severity, and the
    dashboard would have quietly grown an opinion about somebody's code.
    """
    for path in api_modules():
        if path.name == "mapping.py" or path.parent.name == "schemas":
            continue
        offending = sorted(constructed_names(path) & PROJECTED_SCHEMAS)
        assert not offending, (
            f"{path.name} builds {offending}; a domain model reaches the wire through "
            f"veritas.api.mapping, and nowhere else"
        )


LLM_ROOT = SOURCE_ROOT / "adapters" / "llm"
REMEDIATION_ROOT = SOURCE_ROOT / "analysis" / "remediation"

#: The same engines the GitHub adapter and the dashboard may not reach into, and
#: for a sharper reason: a model provider that could import the rule engine could
#: produce a finding, which is the one thing
#: ``docs/adr/0001-deterministic-verification.md`` exists to make impossible.
FORBIDDEN_IN_AI: frozenset[str] = FORBIDDEN_IN_GITHUB

#: What no module in the AI subsystem may construct. A suggestion is text plus a
#: provenance record; a component that could build one of these could put a
#: model's opinion where the engine's answer goes.
FORBIDDEN_CONSTRUCTORS: frozenset[str] = frozenset(
    {"Evidence", "Finding", "Reason", "SemanticChange", "Verdict", "Severity"}
)


def ai_modules() -> list[Path]:
    """Return every module of the remediation stage and its provider adapters."""
    return sorted([*REMEDIATION_ROOT.rglob("*.py"), *LLM_ROOT.rglob("*.py")])


def test_the_ai_subsystem_exists():
    assert ai_modules(), "the remediation subsystem was not found; the source root is wrong"


@pytest.mark.parametrize("path", ai_modules(), ids=[path.name for path in ai_modules()])
def test_the_ai_subsystem_cannot_reach_the_engines(path: Path):
    """A language model drafts prose. It may not be able to decide anything.

    The whole product claim is that a verdict comes from a symbol table. An AI
    module that could import the rule engine, the indexer or the extractors
    could reach one itself, and the ordering that makes an LLM safe here would
    be a convention rather than a fact.
    """
    violations = sorted(
        module
        for module in imported_modules(path)
        if any(module == root or module.startswith(f"{root}.") for root in FORBIDDEN_IN_AI)
    )
    assert not violations, (
        f"{path.name} imports {violations}; the AI subsystem drafts text for findings, "
        f"it does not compute them"
    )


@pytest.mark.parametrize("path", ai_modules(), ids=[path.name for path in ai_modules()])
def test_the_ai_subsystem_never_constructs_a_verdict_or_its_evidence(path: Path):
    """Reading a model's answer must not be able to produce a finding.

    ``SuggestedFix`` is built here, deliberately - it is the one domain object a
    drafted patch becomes. Everything that carries or justifies a verdict is
    not, so no code path exists by which generated text becomes a citation.
    """
    offending = sorted(constructed_names(path) & FORBIDDEN_CONSTRUCTORS)
    assert not offending, (
        f"{path.name} constructs {offending}; a model's answer becomes a suggestion, "
        f"never evidence or a verdict"
    )


def test_the_pipeline_does_not_run_remediation():
    """An analysis stays deterministic, offline and free.

    Remediation is a paid network call that may fail. Folding it into the
    sequence every surface runs would make those three properties conditional on
    configuration, and the golden corpus depends on all three.
    """
    reached = imported_modules(SOURCE_ROOT / "analysis" / "pipeline.py")
    violations = sorted(module for module in reached if "remediation" in module)
    assert not violations, (
        f"the pipeline imports {violations}; remediation is a stage a caller runs after it"
    )


def test_the_provider_port_does_not_live_in_the_core():
    """``LlmProvider`` is an analysis-layer port, and must stay one.

    A ``Prompt`` and a ``Completion`` are the remediation package's nouns.
    Promoting them into ``veritas.core`` to satisfy a pattern would put a model
    vendor's vocabulary in the domain model - the same argument
    ``docs/adr/0009-dashboard-and-persistence.md`` made about ``OutcomeStore``.
    """
    assert (REMEDIATION_ROOT / "provider.py").is_file(), "the provider port has moved"
    for path in sorted((SOURCE_ROOT / "core" / "ports").glob("*.py")):
        source = path.read_text(encoding="utf-8")
        assert "LlmProvider" not in source, (
            f"{path.name} names LlmProvider; the port belongs to veritas.analysis"
        )


def test_the_storage_port_does_not_live_in_the_core():
    """``OutcomeStore`` is an analysis-layer port, and must stay one.

    It takes an ``AnalysisOutcome``, which carries diagnostics, which belong to
    ``veritas.analysis``. Moving the port into ``veritas.core`` would require
    moving ``Diagnostic`` with it and rewriting three frozen phases - the change
    ``docs/adr/0009-dashboard-and-persistence.md`` declines to make.
    """
    assert (SOURCE_ROOT / "analysis" / "storage.py").is_file(), "the storage port has moved"
    core_ports = sorted((SOURCE_ROOT / "core" / "ports").glob("*.py"))
    for path in core_ports:
        source = path.read_text(encoding="utf-8")
        assert "OutcomeStore" not in source, (
            f"{path.name} names OutcomeStore; the port belongs to veritas.analysis"
        )
