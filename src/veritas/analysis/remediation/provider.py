"""Port: sending one prompt to one language model.

An analysis-layer port rather than one in :mod:`veritas.core.ports`, for the
reason ``docs/adr/0009-dashboard-and-persistence.md`` gives about ``OutcomeStore``:
its argument and its return type both belong to this package, and promoting them
into the core to satisfy a pattern would move remediation's vocabulary into the
domain model. Adapters may import the analysis layer, so
:mod:`veritas.adapters.llm` implements this from where it sits.

**The port is one method, and it takes no history.** There is no session, no
conversation, no thread id and nowhere to put one: a provider is a pure function
from a prompt to a completion, so two remediation requests cannot influence each
other even if a deployment runs thousands of them. That is a property of the
signature rather than a rule an implementation has to remember.

**Streaming is deliberately absent.** A partial response cannot be parsed into a
patch, and the only consumer here waits for the whole answer before it can do
anything at all. Adding it would widen the port for no caller; recorded as debt
instead.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum

from veritas.analysis.remediation.models import Completion, Prompt
from veritas.shared.errors import DomainValidationError

__all__ = ["LlmProvider", "ProviderIdentity", "ProviderName"]


class ProviderName(StrEnum):
    """The model providers Veritas ships an adapter for.

    The same names :class:`~veritas.shared.config.Settings` accepts in
    ``VERITAS_LLM_PROVIDER``. Config cannot import this enum - the shared kernel
    imports nothing from ``veritas`` - so the two lists are kept in step by a
    test rather than by an import.
    """

    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    OLLAMA = "ollama"


@dataclass(frozen=True, slots=True)
class ProviderIdentity:
    """Which model answered, as it will be recorded on the suggestion."""

    name: str
    model: str

    def __post_init__(self) -> None:
        for field_name, value in (("name", self.name), ("model", self.model)):
            if not value.strip():
                raise DomainValidationError("Provider identity is incomplete", field=field_name)


class LlmProvider(ABC):
    """Turns one prompt into one completion, and knows nothing else."""

    @property
    @abstractmethod
    def identity(self) -> ProviderIdentity:
        """Which provider and model this is, for the generation record."""

    @abstractmethod
    def complete(self, prompt: Prompt) -> Completion:
        """Return the model's answer to ``prompt``.

        Implementations must be stateless: the same prompt must produce a
        request that depends on nothing but the prompt and the configuration
        fixed at construction.

        Raises:
            IntegrationError: If the provider could not be reached, rejected the
                request, or answered in a shape this adapter cannot read. Never
                with the credential in the error context.
        """
