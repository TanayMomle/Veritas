"""Receiving a webhook delivery, and deciding what it is.

No HTTP server, and no framework. The receiver takes the headers and the raw
body and returns a :data:`~veritas.adapters.github.events.ReceiveResult`; mapping
that to a status code belongs to whatever serves the endpoint, which phase 5
deliberately does not choose. A framework here would be the first runtime
dependency outside an install extra, for a function that is a signature check and
a parse.

**The signature is checked against the raw bytes, before anything is parsed.**
Re-serialising the payload and hashing that would compare a hash of Veritas'
JSON encoder against a hash of GitHub's, which agree until the day a payload
contains a non-ASCII repository name. The body is therefore ``bytes`` all the way
to :func:`hmac.compare_digest`, and nothing before that line trusts it.

**A rejection never explains itself in detail.** The endpoint is public and
unauthenticated by definition, so the reason is a fixed string: telling a caller
which byte of its forged signature was wrong is telling it how to forge a better
one.
"""

from __future__ import annotations

import hmac
import json
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Final

from veritas.adapters.github.events import (
    ANALYSED_ACTIONS,
    Accepted,
    Ignored,
    IgnoreReason,
    PullRequestTarget,
    ReceiveResult,
    Rejected,
)
from veritas.shared.errors import DomainValidationError

__all__ = [
    "EVENT_HEADER",
    "SIGNATURE_HEADER",
    "WebhookReceiver",
    "signature_for",
    "verify_signature",
]

#: The header carrying the HMAC. GitHub also sends ``X-Hub-Signature`` (SHA-1);
#: it is deliberately not accepted, because offering a weaker algorithm beside a
#: stronger one lets a forger choose.
SIGNATURE_HEADER: Final = "X-Hub-Signature-256"

#: The header naming the event type.
EVENT_HEADER: Final = "X-GitHub-Event"

#: The prefix GitHub puts in front of the hex digest.
_PREFIX: Final = "sha256="

#: The only event types that reach a decision. ``check_suite`` is here for the
#: "Re-run all checks" button, which is the only way a reviewer can ask for a
#: fresh analysis of an unchanged commit.
_PULL_REQUEST: Final = "pull_request"
_CHECK_SUITE: Final = "check_suite"


def signature_for(secret: str, body: bytes) -> str:
    """Return the signature GitHub would send for ``body``.

    Exposed because a test that hard-codes digests tests the digests, and
    because the client side of a webhook is the same computation.
    """
    digest = hmac.new(secret.encode("utf-8"), body, sha256).hexdigest()
    return f"{_PREFIX}{digest}"


def verify_signature(secret: str, body: bytes, provided: str | None) -> bool:
    """Return whether ``provided`` is the signature for ``body`` under ``secret``.

    Constant-time in the comparison. An absent or malformed header is ``False``
    rather than an error: a caller must not be able to tell "you sent no
    signature" from "you sent the wrong one" by timing or by branch.
    """
    if not provided or not secret:
        return False
    return hmac.compare_digest(signature_for(secret, body), provided)


@dataclass(frozen=True, slots=True)
class WebhookReceiver:
    """Turns one raw delivery into a decision.

    Attributes:
        secret: The webhook secret configured on the GitHub App. Empty is not a
            way to disable verification - :func:`verify_signature` refuses an
            empty secret, so a misconfigured deployment rejects everything
            rather than accepting anything.
    """

    secret: str

    def receive(self, headers: Mapping[str, str], body: bytes) -> ReceiveResult:
        """Return what should happen about this delivery.

        Args:
            headers: The request headers. Looked up case-insensitively, because
                every HTTP server spells them differently.
            body: The request body, exactly as received. Never re-encoded.
        """
        lookup = {key.lower(): value for key, value in headers.items()}
        if not verify_signature(self.secret, body, lookup.get(SIGNATURE_HEADER.lower())):
            return Rejected("The delivery signature is missing or invalid")

        event = lookup.get(EVENT_HEADER.lower(), "")
        if event not in {_PULL_REQUEST, _CHECK_SUITE}:
            return Ignored(IgnoreReason.UNSUPPORTED_EVENT, event)

        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return Rejected("The delivery body is not valid JSON")
        if not isinstance(payload, dict):
            return Rejected("The delivery body is not a JSON object")

        if event == _CHECK_SUITE:
            return _check_suite(payload)
        return _pull_request(payload)


def _pull_request(payload: Mapping[str, Any]) -> ReceiveResult:
    """Return the decision for a ``pull_request`` delivery."""
    action = _text(payload.get("action"))
    if action not in ANALYSED_ACTIONS:
        return Ignored(IgnoreReason.UNSUPPORTED_ACTION, action)
    pull_request = payload.get("pull_request")
    if not isinstance(pull_request, dict):
        return Rejected("The delivery carried no pull request")
    return _target(payload, pull_request)


def _check_suite(payload: Mapping[str, Any]) -> ReceiveResult:
    """Return the decision for a ``check_suite`` delivery.

    Only ``rerequested`` is acted on, and only for a suite that names exactly
    one pull request. A suite spanning several - a commit pushed to two open
    branches - gives no way to choose which base to compare against, and picking
    the first would attach a review to a pull request nobody re-ran.
    """
    if _text(payload.get("action")) != "rerequested":
        return Ignored(IgnoreReason.UNSUPPORTED_ACTION, _text(payload.get("action")))
    suite = payload.get("check_suite")
    if not isinstance(suite, dict):
        return Rejected("The delivery carried no check suite")
    pull_requests = suite.get("pull_requests")
    if not isinstance(pull_requests, list) or len(pull_requests) != 1:
        return Ignored(IgnoreReason.UNSUPPORTED_EVENT, "check_suite names no single pull request")
    pull_request = pull_requests[0]
    if not isinstance(pull_request, dict):
        return Rejected("The delivery carried no pull request")
    return _target(payload, pull_request)


def _target(payload: Mapping[str, Any], pull_request: Mapping[str, Any]) -> ReceiveResult:
    """Return the target this pull request describes, or why it was not analysed.

    The draft and state checks are here rather than in the event branches
    because they are properties of the pull request, and a ``check_suite``
    rerun of a draft is as pointless as a ``pull_request`` event about one.
    """
    if pull_request.get("draft") is True:
        return Ignored(IgnoreReason.DRAFT)
    state = _text(pull_request.get("state"))
    if state and state != "open":
        return Ignored(IgnoreReason.CLOSED, state)

    repository = _text(_dig(payload, "repository", "full_name"))
    number = pull_request.get("number")
    base = _text(_dig(pull_request, "base", "sha"))
    head = _text(_dig(pull_request, "head", "sha"))
    if not isinstance(number, int) or isinstance(number, bool):
        return Rejected("The delivery carried no pull request number")

    try:
        target = PullRequestTarget(
            repository=repository,
            number=number,
            base_sha=base,
            head_sha=head,
            installation_id=_installation(payload),
        )
    except DomainValidationError:
        # The payload parsed and described something that is not a pull request
        # this can analyse. Rejecting rather than ignoring: an ignored delivery
        # means "not my business", and a malformed one is somebody's bug.
        return Rejected("The delivery did not describe a complete pull request")
    return Accepted(target)


def _installation(payload: Mapping[str, Any]) -> int | None:
    """Return the installation id, when the delivery came through an App."""
    identifier = _dig(payload, "installation", "id")
    if isinstance(identifier, bool) or not isinstance(identifier, int):
        return None
    return identifier


def _dig(payload: Mapping[str, Any], *keys: str) -> object:
    """Return a nested value, or ``None`` if any step is missing or not a map."""
    current: object = payload
    for key in keys:
        if not isinstance(current, Mapping):
            return None
        current = current.get(key)
    return current


def _text(value: object) -> str:
    """Return ``value`` if it is a string, otherwise the empty string."""
    return value if isinstance(value, str) else ""
