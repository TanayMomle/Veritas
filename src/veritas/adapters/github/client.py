"""Talking to GitHub, behind an interface narrow enough to fake completely.

:class:`GitHubClient` is a :class:`~typing.Protocol` listing the five calls the
pull-request workflow makes, and nothing else. Everything above it - the
publisher, the workflow, both renderers - is written against the protocol, so the
whole of phase 5 is exercised end to end by a recording double with no socket,
no token and no rate limit. That is the same property
``docs/adr/0002-hexagonal-architecture.md`` built the CLI first to prove, applied
one layer out.

It is a ``Protocol`` rather than a port in :mod:`veritas.core.ports` on purpose:
these are GitHub's nouns. A check run is not a domain concept, and promoting one
into the core to satisfy a pattern is how a domain model ends up describing a
vendor.

:class:`HttpGitHubClient` is the one implementation, built on
:mod:`urllib.request` because a third-party HTTP library would be the first
runtime dependency outside an install extra. The request-building is separated
from the sending by :data:`Transport`, so what would be sent is assertable
without pretending a socket exists.

**Authentication is injected, and this phase mints nothing.** A GitHub App
authenticates by signing a JWT with an RSA private key, which needs a
cryptography library and a network round trip that no offline test can exercise.
:class:`TokenProvider` is the seam for it; what ships is
:class:`StaticTokenProvider`, which is what a GitHub Actions job or a
personal-access-token deployment already has. Recorded as debt rather than
half-built.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Protocol, runtime_checkable

from veritas.adapters.github.checks import CheckRunRequest
from veritas.adapters.github.events import PullRequestTarget
from veritas.adapters.github.review import ReviewComment
from veritas.shared.errors import PublishError

__all__ = [
    "GITHUB_API_ROOT",
    "ExistingComment",
    "GitHubClient",
    "HttpGitHubClient",
    "Request",
    "Response",
    "StaticTokenProvider",
    "TokenProvider",
    "Transport",
    "urllib_transport",
]

#: Where the API lives. Configurable so GitHub Enterprise Server, whose API is
#: at ``https://host/api/v3``, needs no second client.
GITHUB_API_ROOT: Final = "https://api.github.com"

#: The media type that selects the documented, stable response shapes.
_ACCEPT: Final = "application/vnd.github+json"

#: The API version header. Pinned, so a future default cannot silently change a
#: response this code parses.
_API_VERSION: Final = "2022-11-28"

_TIMEOUT_SECONDS: Final = 30


@dataclass(frozen=True, slots=True)
class ExistingComment:
    """A review comment already on the pull request.

    Attributes:
        identifier: GitHub's comment id, needed to update or delete it.
        body: The comment text, and the only place a fingerprint marker can be.
        path: The file it is attached to.
        author: The login that posted it. A marker proves only that somebody
            typed one - anyone commenting on the pull request can - so ownership
            needs a second signal that a participant cannot supply.
    """

    identifier: int
    body: str
    path: str = ""
    author: str = ""


@runtime_checkable
class TokenProvider(Protocol):
    """Supplies the credential a request authenticates with."""

    def token(self, installation_id: int | None) -> str:
        """Return a token authorised for ``installation_id``.

        Raises:
            PublishError: If no credential could be obtained.
        """


@dataclass(frozen=True, slots=True)
class StaticTokenProvider:
    """One token, supplied at construction and used for everything.

    What a GitHub Actions job has in ``GITHUB_TOKEN``, and what a single-tenant
    deployment has in a personal access token. It ignores the installation id
    because it has only one credential to give - which is honest, and which a
    multi-installation App will have to replace rather than extend.
    """

    value: str = field(repr=False)

    def token(self, installation_id: int | None) -> str:
        """Return the configured token.

        Raises:
            PublishError: If no token was configured. Failing here rather than
                sending an unauthenticated request keeps the error about the
                deployment instead of about a 401 from GitHub.
        """
        del installation_id
        if not self.value:
            raise PublishError("No GitHub token was configured")
        return self.value


@runtime_checkable
class GitHubClient(Protocol):
    """Every call the pull-request workflow makes to a forge."""

    def create_check_run(self, target: PullRequestTarget, request: CheckRunRequest) -> int:
        """Create a check run and return its id.

        Raises:
            PublishError: If the forge rejected it.
        """

    def update_check_run(
        self, target: PullRequestTarget, check_run_id: int, request: CheckRunRequest
    ) -> None:
        """Complete or amend an existing check run.

        Raises:
            PublishError: If the forge rejected it.
        """

    def list_review_comments(self, target: PullRequestTarget) -> tuple[ExistingComment, ...]:
        """Return every review comment currently on the pull request.

        Raises:
            PublishError: If the forge rejected it.
        """

    def create_review_comments(
        self, target: PullRequestTarget, comments: Sequence[ReviewComment], body: str
    ) -> None:
        """Post one review carrying ``comments``.

        One review rather than one call per comment: a review is a single
        notification, and a bot that sends thirty is a bot that gets muted.

        Raises:
            PublishError: If the forge rejected it.
        """

    def update_review_comment(
        self, target: PullRequestTarget, comment_id: int, body: str
    ) -> None:
        """Replace the body of an existing review comment.

        Raises:
            PublishError: If the forge rejected it.
        """


@dataclass(frozen=True, slots=True)
class Request:
    """One HTTP call, as data.

    Built by :class:`HttpGitHubClient` and handed to a :data:`Transport`, so a
    test can assert the method, the path and the body without a socket.
    """

    method: str
    url: str
    headers: Mapping[str, str]
    body: bytes | None = None


@dataclass(frozen=True, slots=True)
class Response:
    """What came back.

    Attributes:
        status: The HTTP status code.
        body: The raw response body.
    """

    status: int
    body: bytes = b""

    def json(self) -> object:
        """Return the body parsed as JSON, or ``None`` if it is not JSON.

        Never raises: a malformed body from the forge is handled where the value
        is used, by the caller that knows what it expected to find.
        """
        if not self.body:
            return None
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None


#: How a request is actually sent. Injected so the client's request-building is
#: testable in isolation from the network.
Transport = Callable[[Request], Response]


@dataclass(frozen=True, slots=True)
class HttpGitHubClient:
    """A :class:`GitHubClient` over the REST API.

    Attributes:
        tokens: Where the credential comes from.
        api_root: The API base URL, without a trailing slash.
        transport: How a request is sent. Defaults to :mod:`urllib.request`.
    """

    tokens: TokenProvider
    api_root: str = GITHUB_API_ROOT
    transport: Transport | None = None

    def create_check_run(self, target: PullRequestTarget, request: CheckRunRequest) -> int:
        """Create a check run and return its id.

        Raises:
            PublishError: If the forge rejected it, or returned no id.
        """
        response = self._send(
            target, "POST", f"/repos/{target.repository}/check-runs", _check_run_body(request)
        )
        payload = response.json()
        identifier = payload.get("id") if isinstance(payload, dict) else None
        if not isinstance(identifier, int) or isinstance(identifier, bool):
            raise PublishError("GitHub returned a check run without an id", status=response.status)
        return identifier

    def update_check_run(
        self, target: PullRequestTarget, check_run_id: int, request: CheckRunRequest
    ) -> None:
        """Complete or amend an existing check run.

        Raises:
            PublishError: If the forge rejected it.
        """
        self._send(
            target,
            "PATCH",
            f"/repos/{target.repository}/check-runs/{check_run_id}",
            _check_run_body(request),
        )

    def list_review_comments(self, target: PullRequestTarget) -> tuple[ExistingComment, ...]:
        """Return every review comment on the pull request, following pages.

        Raises:
            PublishError: If the forge rejected it.
        """
        found: list[ExistingComment] = []
        for page in range(1, _MAX_PAGES + 1):
            path = (
                f"/repos/{target.repository}/pulls/{target.number}/comments"
                f"?per_page={_PAGE_SIZE}&page={page}"
            )
            payload = self._send(target, "GET", path, None).json()
            if not isinstance(payload, list) or not payload:
                break
            found.extend(_comment(item) for item in payload if isinstance(item, dict))
            if len(payload) < _PAGE_SIZE:
                break
        return tuple(found)

    def create_review_comments(
        self, target: PullRequestTarget, comments: Sequence[ReviewComment], body: str
    ) -> None:
        """Post one review carrying ``comments``.

        Raises:
            PublishError: If the forge rejected it.
        """
        self._send(
            target,
            "POST",
            f"/repos/{target.repository}/pulls/{target.number}/reviews",
            {
                "commit_id": target.head_sha,
                # Always a comment, never a change request. The check run is the
                # gate; a bot that demands changes is a bot that gets muted.
                "event": "COMMENT",
                "body": body,
                "comments": [
                    {"path": comment.path, "line": comment.line, "body": comment.body}
                    for comment in comments
                ],
            },
        )

    def update_review_comment(
        self, target: PullRequestTarget, comment_id: int, body: str
    ) -> None:
        """Replace the body of an existing review comment.

        Raises:
            PublishError: If the forge rejected it.
        """
        self._send(
            target,
            "PATCH",
            f"/repos/{target.repository}/pulls/comments/{comment_id}",
            {"body": body},
        )

    def _send(
        self,
        target: PullRequestTarget,
        method: str,
        path: str,
        payload: Mapping[str, Any] | None,
    ) -> Response:
        """Send one request and return the response.

        Raises:
            PublishError: If the credential could not be obtained, the request
                could not be sent, or the forge answered outside the 2xx range.
        """
        request = Request(
            method=method,
            url=f"{self.api_root}{path}",
            headers=self._headers(target),
            body=None if payload is None else json.dumps(payload).encode("utf-8"),
        )
        send = urllib_transport if self.transport is None else self.transport
        response = send(request)
        if not 200 <= response.status < 300:  # noqa: PLR2004 - the HTTP success range
            raise PublishError(
                "GitHub rejected the request",
                method=method,
                path=path,
                status=response.status,
                detail=response.body[:500].decode("utf-8", errors="replace"),
            )
        return response

    def _headers(self, target: PullRequestTarget) -> dict[str, str]:
        """Return the headers every request carries.

        Raises:
            PublishError: If no credential could be obtained.
        """
        return {
            "Accept": _ACCEPT,
            "Authorization": f"Bearer {self.tokens.token(target.installation_id)}",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": _API_VERSION,
        }


#: Comments per page. GitHub's maximum, because the fewer pages the fewer calls.
_PAGE_SIZE: Final = 100

#: How many pages are followed before the listing gives up. A pull request with
#: ten thousand review comments is not one an idempotency check can help.
_MAX_PAGES: Final = 20


def _check_run_body(request: CheckRunRequest) -> dict[str, Any]:
    """Return the check run as the API's payload."""
    body: dict[str, Any] = {
        "name": request.name,
        "head_sha": request.head_sha,
        "status": "in_progress" if request.conclusion is None else "completed",
        "output": {
            "title": request.title,
            "summary": request.summary,
            "text": request.text,
        },
    }
    if request.conclusion is not None:
        body["conclusion"] = request.conclusion.value
    return body


def _comment(payload: Mapping[str, Any]) -> ExistingComment:
    """Return one existing comment from an API item.

    Every field is defaulted rather than demanded. A comment this cannot read is
    a comment with no fingerprint, and one with no fingerprint is one the
    publisher will never touch - which is the right outcome for anything it does
    not understand.
    """
    identifier = payload.get("id")
    user = payload.get("user")
    return ExistingComment(
        identifier=identifier if isinstance(identifier, int) else 0,
        body=_string(payload.get("body")),
        path=_string(payload.get("path")),
        author=_string(user.get("login")) if isinstance(user, Mapping) else "",
    )


def _string(value: object) -> str:
    """Return ``value`` if it is a string, otherwise the empty string."""
    return value if isinstance(value, str) else ""


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect handler that refuses instead of following.

    ``urllib`` carries every header except ``Content-Length`` and
    ``Content-Type`` to a redirect target, including one on another host - so a
    ``302`` from an API root would hand this client's ``Authorization`` header
    to whoever sent it. A renamed repository is the only redirect GitHub issues
    on these endpoints, and failing loudly on one is better than shipping a
    token to an address nobody configured.

    Duplicated from ``adapters/llm/transport.py`` rather than shared, on the
    same argument as debt item 40: consolidating the two standard-library
    transports is a change to a frozen module for no behaviour difference.
    """

    def redirect_request(self, *arguments: object, **keywords: object) -> None:
        """Refuse every redirect.

        ``None`` tells ``urllib`` that no new request should be made, so the
        response surfaces as the redirect status it is rather than being
        followed. The signature is the base class's, widened: nothing here reads
        any of it.
        """


def _opener() -> urllib.request.OpenerDirector:
    """Return an opener that does not follow redirects."""
    return urllib.request.build_opener(_NoRedirects)


def urllib_transport(request: Request) -> Response:
    """Send ``request`` with the standard library. The default :data:`Transport`.

    Public because it is the reference implementation of the seam: a deployment
    that needs a proxy, a retry policy or a rate-limit backoff wraps this rather
    than reimplementing the request handling underneath it.

    Raises:
        PublishError: If the request could not be sent at all. An HTTP error
            status is a :class:`Response`, not an exception - the caller decides
            what a 404 means, and for a check run it means something different
            from what it means for a comment.
    """
    prepared = urllib.request.Request(  # noqa: S310 - the scheme is checked below
        url=request.url,
        method=request.method,
        data=request.body,
        headers=dict(request.headers),
    )
    if prepared.type not in {"https", "http"}:
        raise PublishError("The GitHub API root is not an HTTP URL", url=request.url)
    try:
        with _opener().open(prepared, timeout=_TIMEOUT_SECONDS) as answer:
            return Response(status=answer.status, body=answer.read())
    except urllib.error.HTTPError as error:
        return Response(status=error.code, body=error.read())
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise PublishError(
            "GitHub could not be reached", url=request.url, reason=str(error)
        ) from None
