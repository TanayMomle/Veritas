"""Helpers for the phase 7 tests: findings to repair, and a provider that isn't.

:class:`RecordingProvider` is a complete fake, for the reason
``tests/github.py`` gives about the forge: what matters about the remediation
stage is which prompt it builds and what it does with the answer, and a real
model would make both untestable rather than more convincing. Nothing in this
suite reaches a network, and no test needs a key.

The findings are the ones the phase 5 snapshots already use, relocated onto the
documents below - so a prompt snapshot is anchored to a finding another phase's
snapshot already pins.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

from tests.github import removed_constant as github_removed_constant
from tests.github import renamed_parameter as github_renamed_parameter
from veritas.adapters.llm.transport import Request, Response
from veritas.analysis.remediation.models import Completion, Prompt, TokenUsage
from veritas.analysis.remediation.provider import LlmProvider, ProviderIdentity
from veritas.core.models.documents import Document, DocumentKind
from veritas.core.models.findings import Finding
from veritas.shared.config import Settings

GOLDEN_ROOT = Path(__file__).resolve().parent / "fixtures" / "remediation"

GUIDE_PROMPT_SNAPSHOT = "renamed_parameter.prompt.txt"
README_PROMPT_SNAPSHOT = "removed_constant.prompt.txt"

#: The instant every generated suggestion in this suite is stamped with.
FROZEN_NOW = datetime(2026, 8, 7, 12, 0, 0, tzinfo=UTC)

#: A well-formed answer, in the format the templates demand.
ANSWER = """\
<replacement>
    client.fetch(url, timeout_s=60)
</replacement>
<explanation>
The parameter was renamed to timeout_s and its default is now 60.
</explanation>
<commit>
docs: rename the documented timeout parameter
</commit>"""

GUIDE = """\
# Client guide

Fetching a document is one call.

    client.fetch(url, timeout=30)

The call blocks until the response is complete.
"""

README = """\
# mypkg

A small HTTP client.

The default timeout is 30 seconds.

Everything else is configured per request.
"""


def frozen_clock() -> datetime:
    """Return a fixed instant, so generation metadata is comparable."""
    return FROZEN_NOW


def read_snapshot(name: str) -> str:
    """Return a recorded prompt."""
    return (GOLDEN_ROOT / name).read_text(encoding="utf-8")


def write_snapshot(name: str, content: str) -> None:
    """Overwrite a recorded prompt. Used only by the regenerator.

    Newlines are written literally for the reason ``tests.golden`` gives:
    development happens on Windows and CI runs on Linux.
    """
    GOLDEN_ROOT.mkdir(parents=True, exist_ok=True)
    (GOLDEN_ROOT / name).write_text(content, encoding="utf-8", newline="\n")


def guide_document() -> Document:
    """Return the document :func:`renamed_parameter` was extracted from."""
    return Document.create("docs/guide.md", GUIDE, DocumentKind.MARKDOWN)


def readme_document() -> Document:
    """Return the document :func:`removed_constant` was extracted from."""
    return Document.create("README.md", README, DocumentKind.MARKDOWN)


def renamed_parameter() -> Finding:
    """Return the phase 5 finding, relocated onto :func:`guide_document`."""
    return _at(github_renamed_parameter(), line=5)


def removed_constant() -> Finding:
    """Return the phase 5 constant finding, relocated onto :func:`readme_document`."""
    return _at(github_removed_constant(), line=5)


def _at(finding: Finding, *, line: int) -> Finding:
    """Return ``finding`` with its claim anchored to a line the fixture has.

    The phase 5 findings cite line numbers from a repository that does not exist
    here. A prompt quotes the documentation at the claim's location, so the claim
    has to point at a line the fixture document actually holds.
    """
    location = finding.claim.location
    moved = location.shifted(line - location.start_line)
    return replace(finding, claim=replace(finding.claim, location=moved))


@dataclass
class RecordingProvider(LlmProvider):
    """A model that answers from a script and records what it was asked.

    Attributes:
        answers: Completions to return, in order. The last one repeats, so a
            test that sends two prompts need not supply two answers.
        prompts: Every prompt received, in order.
        provider_name: The provider recorded on the suggestion.
        model: The model recorded on the suggestion.
        failure: Raised instead of answering, for the best-effort tests.
    """

    answers: list[Completion] = field(default_factory=lambda: [Completion(text=ANSWER)])
    prompts: list[Prompt] = field(default_factory=list)
    provider_name: str = "fake"
    model: str = "fake-1"
    failure: Exception | None = None

    @property
    def identity(self) -> ProviderIdentity:
        return ProviderIdentity(name=self.provider_name, model=self.model)

    def complete(self, prompt: Prompt) -> Completion:
        self.prompts.append(prompt)
        if self.failure is not None:
            raise self.failure
        return self.answers[min(len(self.prompts) - 1, len(self.answers) - 1)]

    @property
    def prompt(self) -> Prompt:
        """The only prompt sent, for a test that sent one."""
        assert len(self.prompts) == 1, f"expected one prompt, got {len(self.prompts)}"
        return self.prompts[0]


def completion(text: str, *, tokens: tuple[int, int] | None = None) -> Completion:
    """Return a completion carrying ``text`` and, optionally, a usage record."""
    if tokens is None:
        return Completion(text=text)
    return Completion(text=text, usage=TokenUsage(input_tokens=tokens[0], output_tokens=tokens[1]))


@dataclass
class RecordingTransport:
    """An HTTP transport that answers from a script and records the requests."""

    response: Response = field(default_factory=lambda: Response(status=200, body=b"{}"))
    requests: list[Request] = field(default_factory=list)

    def __call__(self, request: Request) -> Response:
        self.requests.append(request)
        return self.response

    @property
    def request(self) -> Request:
        """The only request sent, for a test that sent one."""
        assert len(self.requests) == 1, f"expected one request, got {len(self.requests)}"
        return self.requests[0]

    def payload(self) -> dict[str, object]:
        """Return the body of the only request, decoded."""
        body = self.request.body
        assert body is not None, "the request carried no body"
        decoded: dict[str, object] = json.loads(body.decode("utf-8"))
        return decoded


def json_response(payload: object, *, status: int = 200) -> Response:
    """Return a response carrying ``payload`` as JSON."""
    return Response(status=status, body=json.dumps(payload).encode("utf-8"))


def settings_for(
    *,
    provider: str = "anthropic",
    model: str = "claude-sonnet-5",
    api_key: str | None = "a-key",
    base_url: str | None = None,
    enabled: bool = True,
) -> Settings:
    """Return settings with remediation enabled, for the composition tests."""
    return Settings(
        remediation_enabled=enabled,
        llm_provider=provider,
        llm_model=model,
        llm_api_key=api_key,
        llm_base_url=base_url,
    )
