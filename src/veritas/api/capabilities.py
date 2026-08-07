"""What this deployment can do, decided once and reported honestly.

Veritas is a base install with nothing in it and four optional extras
(``docs/adr/0003-optional-embeddings.md``). A dashboard that assumed any of them
would show a reader an empty table for a feature that was never installed, and
"no findings" is the one answer this project exists to stop being ambiguous.

So every optional behaviour is detected here, once, and every answer carries the
reason. The reason is the load-bearing half: *"history is unavailable"* sends a
reader to the issue tracker, *"history is in memory only because
`VERITAS_DATABASE_URL` is `memory://`"* sends them to the environment.

Detection is by import, never by version string or by trying the feature. A
capability is available when the thing that implements it can be loaded; that is
the same test the runtime will apply, one request later.
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from typing import Final

from veritas.analysis.storage import OutcomeStore
from veritas.api.schemas.capabilities import CapabilitiesOut, CapabilityOut
from veritas.core.models.analysis import REPORT_SCHEMA_VERSION
from veritas.shared.config import Settings

__all__ = [
    "API_VERSION",
    "Capability",
    "CapabilityReport",
    "capabilities_for",
    "describe",
]

#: The shape of these responses. Bumped when a DTO changes in a way a client
#: must notice; independent of the report's own schema version, which describes
#: what a report *means*.
API_VERSION: Final = "1"


class Capability:
    """The names a client may look for. Stable; a name is never reused."""

    PERSISTENCE: Final = "persistence"
    HISTORY: Final = "history"
    ANALYSIS: Final = "analysis"
    REVISION_COMPARISON: Final = "revision_comparison"
    REMEDIATION: Final = "remediation"
    EMBEDDINGS: Final = "embeddings"


@dataclass(frozen=True, slots=True)
class CapabilityReport:
    """Everything the dashboard must not assume, as plain data.

    Separate from the DTO so it can be consulted by a router - which needs to
    refuse a request the deployment cannot serve - without going through a
    response model.
    """

    version: str
    capabilities: tuple[CapabilityOut, ...]

    def get(self, name: str) -> CapabilityOut | None:
        """Return the named capability, or ``None`` if it is not reported."""
        for capability in self.capabilities:
            if capability.name == name:
                return capability
        return None

    def available(self, name: str) -> bool:
        """Return whether the named capability can be used."""
        capability = self.get(name)
        return capability is not None and capability.available

    def to_out(self) -> CapabilitiesOut:
        """Return the wire shape."""
        return CapabilitiesOut(
            version=self.version,
            report_schema_version=REPORT_SCHEMA_VERSION,
            api_version=API_VERSION,
            capabilities=list(self.capabilities),
        )


def describe(  # noqa: PLR0913 - one argument per thing that decides a capability
    settings: Settings,
    store: OutcomeStore,
    *,
    version: str,
    durable: bool,
    analysis_root: str | None,
    engine: bool = True,
) -> CapabilityReport:
    """Return what this deployment can do.

    Args:
        settings: Process configuration, for the features it switches on.
        store: The store actually in use. Present here so the report describes
            what is wired rather than what was configured.
        version: The Veritas version being served.
        durable: Whether the store survives the process.
        analysis_root: The directory new analyses may be requested under, or
            ``None`` when running one is not offered.
        engine: Whether an analysis pipeline could be built at all.
    """
    return CapabilityReport(
        version=version,
        capabilities=(
            _persistence(store, durable=durable),
            _history(durable=durable),
            _analysis(analysis_root, engine=engine),
            _revision_comparison(),
            _remediation(settings),
            _embeddings(settings),
        ),
    )


def capabilities_for(report: CapabilityReport) -> CapabilitiesOut:
    """Return the wire shape of ``report``."""
    return report.to_out()


def _persistence(store: OutcomeStore, *, durable: bool) -> CapabilityOut:
    """Whether analyses are kept, and whether keeping them survives a restart."""
    kind = type(store).__name__
    if durable:
        return CapabilityOut(
            name=Capability.PERSISTENCE,
            available=True,
            detail=f"Analyses are stored durably by {kind}.",
        )
    return CapabilityOut(
        name=Capability.PERSISTENCE,
        available=True,
        detail=(
            f"Analyses are held in memory by {kind} and are lost when the process "
            f"stops. Set VERITAS_DATABASE_URL to a sqlite:// path to keep them."
        ),
    )


def _history(*, durable: bool) -> CapabilityOut:
    """Whether more than the current session can be compared."""
    if durable:
        return CapabilityOut(
            name=Capability.HISTORY,
            available=True,
            detail="Analyses from previous runs are readable.",
        )
    return CapabilityOut(
        name=Capability.HISTORY,
        available=False,
        detail=(
            "Only analyses recorded since this process started are readable, because "
            "VERITAS_DATABASE_URL does not name a durable store."
        ),
    )


def _analysis(analysis_root: str | None, *, engine: bool) -> CapabilityOut:
    """Whether a new analysis can be requested through the API.

    Two conditions, and both are real. Indexing needs the ``parsing`` extra; and
    running an analysis means reading a directory this process can see, so it is
    offered only under a root an operator named. Without one, a request could
    name any path on the machine, and an HTTP endpoint that reads arbitrary local
    files is not a feature.

    ``engine`` is what the composition root actually managed to build, so this
    reports a failure to construct the pipeline rather than only the absence of
    the package it needs.
    """
    if not engine or not _installed("tree_sitter"):
        return CapabilityOut(
            name=Capability.ANALYSIS,
            available=False,
            detail="Indexing needs the 'parsing' extra: pip install 'veritas[parsing]'.",
        )
    if analysis_root is None:
        return CapabilityOut(
            name=Capability.ANALYSIS,
            available=False,
            detail=(
                "Set VERITAS_REPOSITORY_ROOT to the directory repositories live under. "
                "Analyses are only run for paths inside it."
            ),
        )
    return CapabilityOut(
        name=Capability.ANALYSIS,
        available=True,
        detail=f"Repositories under {analysis_root} can be analysed.",
    )


def _revision_comparison() -> CapabilityOut:
    """Whether a finding can name the edit that caused it.

    Always false through this API today, and stated rather than omitted. The
    engine and the git adapter both support it; what the dashboard offers is a
    working-tree scan, so the two rules that need change evidence abstain and no
    finding carries a `because:` line. See debt item 33.
    """
    return CapabilityOut(
        name=Capability.REVISION_COMPARISON,
        available=False,
        detail=(
            "Analyses requested here scan the working tree, so findings carry no "
            "cause. Stored analyses from a pull request do; the field is present "
            "on every finding either way."
        ),
    )


def _remediation(settings: Settings) -> CapabilityOut:
    """Whether a finding may arrive with a suggested rewrite.

    There is no install extra to probe. Every model provider is reached over
    :mod:`urllib.request` (``docs/adr/0010-ai-assisted-remediation.md``), so what
    decides this capability is the configuration and nothing else - which means
    the answer names the provider and the model a reader would have to check,
    rather than a package.

    There is deliberately no "enabled but misconfigured" branch either.
    :class:`~veritas.shared.config.Settings` refuses to construct a deployment
    whose provider needs a credential and has none, so the state cannot be
    reached; a branch reporting it would be the untestable code path debt item
    32 objects to elsewhere.
    """
    if not settings.remediation_enabled:
        return CapabilityOut(
            name=Capability.REMEDIATION,
            available=False,
            detail="Disabled. Set VERITAS_REMEDIATION_ENABLED and an API key to enable it.",
        )
    return CapabilityOut(
        name=Capability.REMEDIATION,
        available=True,
        detail=(
            f"Findings may carry a suggested documentation rewrite, drafted by "
            f"{settings.llm_provider} ({settings.llm_model})."
        ),
    )


def _embeddings(settings: Settings) -> CapabilityOut:
    """Whether prose may reach a LIKELY_STALE verdict."""
    if not settings.embeddings_enabled:
        return CapabilityOut(
            name=Capability.EMBEDDINGS,
            available=False,
            detail="Disabled. No claim can reach a likely_stale verdict.",
        )
    if not _installed("sentence_transformers"):
        return CapabilityOut(
            name=Capability.EMBEDDINGS,
            available=False,
            detail="Enabled, but the 'embeddings' extra is not installed.",
        )
    return CapabilityOut(
        name=Capability.EMBEDDINGS,
        available=True,
        detail="Prose with no named symbol may be linked heuristically.",
    )


def _installed(module: str) -> bool:
    """Return whether ``module`` can be imported, without importing it."""
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False
