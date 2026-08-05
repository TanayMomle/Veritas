"""The GitHub adapter: a forge, and nothing else.

This package receives a webhook, obtains two revisions, **calls**
:class:`~veritas.analysis.pipeline.AnalysisPipeline`, and publishes what it
returned. It does not verify documentation, extract a claim, compute a finding,
compare two pieces of text, or consult a language model. Every field of every
comment is read off a :class:`~veritas.core.models.findings.Finding` the engine
already decided.

That is not a convention. ``tests/test_architecture.py`` asserts that no module
here imports the verification or code-intelligence engines, and that the workflow
reaches the pipeline through ``AnalysisPipeline.run``.

Nothing here needs an install extra: the transport is
:mod:`urllib.request` and the signature check is :mod:`hmac`. What is
deliberately absent is GitHub App JWT minting, which needs an RSA signature and
therefore a cryptography library; :class:`~veritas.adapters.github.client.TokenProvider`
is the seam, and what ships is the static credential a CI job already has.
"""

from veritas.adapters.github.checks import (
    CHECK_RUN_NAME,
    CheckConclusion,
    CheckRunRenderer,
    CheckRunRequest,
    conclusion_for,
)
from veritas.adapters.github.client import (
    GITHUB_API_ROOT,
    ExistingComment,
    GitHubClient,
    HttpGitHubClient,
    Request,
    Response,
    StaticTokenProvider,
    TokenProvider,
    Transport,
    urllib_transport,
)
from veritas.adapters.github.events import (
    ANALYSED_ACTIONS,
    Accepted,
    Ignored,
    PullRequestTarget,
    ReceiveResult,
    Rejected,
)
from veritas.adapters.github.publisher import PublishOutcome, PullRequestPublisher
from veritas.adapters.github.review import (
    CommentSurface,
    ReviewComment,
    ReviewRenderer,
    fingerprint_of,
)
from veritas.adapters.github.webhook import (
    EVENT_HEADER,
    SIGNATURE_HEADER,
    WebhookReceiver,
    signature_for,
    verify_signature,
)
from veritas.adapters.github.workflow import (
    ProviderFactory,
    PullRequestWorkflow,
    WorkflowResult,
)

__all__ = [
    "ANALYSED_ACTIONS",
    "CHECK_RUN_NAME",
    "EVENT_HEADER",
    "GITHUB_API_ROOT",
    "SIGNATURE_HEADER",
    "Accepted",
    "CheckConclusion",
    "CheckRunRenderer",
    "CheckRunRequest",
    "CommentSurface",
    "ExistingComment",
    "GitHubClient",
    "HttpGitHubClient",
    "Ignored",
    "ProviderFactory",
    "PublishOutcome",
    "PullRequestPublisher",
    "PullRequestTarget",
    "PullRequestWorkflow",
    "ReceiveResult",
    "Rejected",
    "Request",
    "Response",
    "ReviewComment",
    "ReviewRenderer",
    "StaticTokenProvider",
    "TokenProvider",
    "Transport",
    "WebhookReceiver",
    "WorkflowResult",
    "conclusion_for",
    "fingerprint_of",
    "signature_for",
    "urllib_transport",
    "verify_signature",
]
