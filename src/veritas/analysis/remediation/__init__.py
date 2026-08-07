"""Remediation: drafting the repair for a break the engine already proved.

The one place a language model appears in Veritas, and it appears downstream of
every decision. A finding arrives with a verdict, evidence and a cause; this
package turns it into a prompt, sends that prompt to a provider, and checks what
comes back against the finding before calling it a suggestion. Nothing here can
reach a verdict, and there is no code path by which a model's answer becomes
evidence, a rule id or a severity.

The provider port lives here rather than in :mod:`veritas.core.ports` because a
``Prompt`` and a ``Completion`` are this package's nouns, not the domain's - the
argument ``docs/adr/0009-dashboard-and-persistence.md`` made for ``OutcomeStore``.
Adapters implement it from :mod:`veritas.adapters.llm`.

The stage is not part of :class:`~veritas.analysis.pipeline.AnalysisPipeline`. An
analysis is deterministic, offline and free; remediation is none of those, and
folding an optional network call into the sequence every surface runs would make
the property the pipeline exists to have conditional on configuration. A caller
runs it after an analysis, exactly as the pull-request publisher does.
"""

from veritas.analysis.remediation.builder import PromptBuilder, eligible
from veritas.analysis.remediation.models import (
    PROMPT_SCHEMA_VERSION,
    Completion,
    GenerationMetadata,
    Prompt,
    Suggestion,
    TokenUsage,
)
from veritas.analysis.remediation.parsing import DraftedPatch, parse_completion
from veritas.analysis.remediation.provider import LlmProvider, ProviderIdentity, ProviderName
from veritas.analysis.remediation.service import RemediationService
from veritas.analysis.remediation.templates import PROMPT_VERSION

__all__ = [
    "PROMPT_SCHEMA_VERSION",
    "PROMPT_VERSION",
    "Completion",
    "DraftedPatch",
    "GenerationMetadata",
    "LlmProvider",
    "Prompt",
    "PromptBuilder",
    "ProviderIdentity",
    "ProviderName",
    "RemediationService",
    "Suggestion",
    "TokenUsage",
    "eligible",
    "parse_completion",
]
