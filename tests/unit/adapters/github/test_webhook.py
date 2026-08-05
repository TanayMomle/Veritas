"""What reaches an analysis, and what is turned away at the door.

The signature tests are the ones that carry weight. Everything downstream trusts
the payload absolutely - it names the repository a report is attributed to and
the revisions the engine indexes - so a receiver that accepted an unsigned body
would let anyone on the internet point Veritas at anything.
"""

from __future__ import annotations

import json
from collections.abc import Mapping

import pytest

from tests.github import SECRET, delivery, pull_request_payload
from veritas.adapters.github.events import (
    Accepted,
    Ignored,
    IgnoreReason,
    ReceiveResult,
    Rejected,
)
from veritas.adapters.github.webhook import (
    EVENT_HEADER,
    SIGNATURE_HEADER,
    WebhookReceiver,
    signature_for,
    verify_signature,
)

#: A second secret, so a delivery can be signed by something that is not us.
OTHER_SECRET = "not-the-configured-secret"  # noqa: S105 - a fixture value


def receive(
    headers: Mapping[str, str], body: bytes, *, secret: str = SECRET
) -> ReceiveResult:
    return WebhookReceiver(secret=secret).receive(headers, body)


class TestVerifySignature:
    def test_the_right_signature_verifies(self):
        body = b'{"action": "opened"}'
        assert verify_signature(SECRET, body, signature_for(SECRET, body)) is True

    def test_a_signature_for_other_bytes_does_not(self):
        assert verify_signature(SECRET, b"one", signature_for(SECRET, b"two")) is False

    def test_a_signature_under_another_secret_does_not(self):
        body = b'{"action": "opened"}'
        assert verify_signature(SECRET, body, signature_for("other", body)) is False

    @pytest.mark.parametrize("provided", [None, "", "sha256=", "not-a-signature", "sha1=abc"])
    def test_a_malformed_header_is_false_rather_than_an_error(self, provided):
        assert verify_signature(SECRET, b"{}", provided) is False

    def test_an_empty_secret_verifies_nothing(self):
        """A misconfigured deployment must reject everything, not accept it."""
        body = b"{}"
        assert verify_signature("", body, signature_for("", body)) is False


class TestRejection:
    def test_an_unsigned_delivery_is_rejected(self):
        headers, body = delivery(pull_request_payload(), sign=False)
        assert isinstance(receive(headers, body), Rejected)

    def test_a_delivery_signed_with_the_wrong_secret_is_rejected(self):
        headers, body = delivery(pull_request_payload(), secret=OTHER_SECRET)
        assert isinstance(receive(headers, body), Rejected)

    def test_a_tampered_body_is_rejected(self):
        headers, body = delivery(pull_request_payload())
        assert isinstance(receive(headers, body + b" "), Rejected)

    def test_the_reason_never_quotes_the_payload_or_the_expected_digest(self):
        headers, body = delivery(pull_request_payload(), sign=False)
        result = receive(headers, body)
        assert isinstance(result, Rejected)
        assert "sha256=" not in result.reason
        assert "acme" not in result.reason

    def test_a_signed_body_that_is_not_json_is_rejected(self):
        body = b"not json at all"
        headers = {EVENT_HEADER: "pull_request", SIGNATURE_HEADER: signature_for(SECRET, body)}
        assert isinstance(receive(headers, body), Rejected)

    def test_a_signed_body_that_is_not_an_object_is_rejected(self):
        body = json.dumps([1, 2, 3]).encode("utf-8")
        headers = {EVENT_HEADER: "pull_request", SIGNATURE_HEADER: signature_for(SECRET, body)}
        assert isinstance(receive(headers, body), Rejected)

    def test_a_pull_request_event_with_no_pull_request_is_rejected(self):
        headers, body = delivery({"action": "opened", "repository": {"full_name": "a/b"}})
        assert isinstance(receive(headers, body), Rejected)

    def test_a_payload_missing_a_revision_is_rejected_rather_than_ignored(self):
        payload = pull_request_payload()
        payload["pull_request"] = {**payload["pull_request"], "head": {}}  # type: ignore[dict-item]
        headers, body = delivery(payload)
        assert isinstance(receive(headers, body), Rejected)

    def test_a_payload_with_no_number_is_rejected(self):
        payload = pull_request_payload()
        payload["pull_request"] = {**payload["pull_request"], "number": "forty-two"}  # type: ignore[dict-item]
        headers, body = delivery(payload)
        assert isinstance(receive(headers, body), Rejected)


class TestIgnoring:
    def test_an_event_veritas_does_not_act_on(self):
        headers, body = delivery({"action": "created"}, event="issue_comment")
        result = receive(headers, body)
        assert isinstance(result, Ignored)
        assert result.reason is IgnoreReason.UNSUPPORTED_EVENT

    @pytest.mark.parametrize(
        "action", ["labeled", "assigned", "edited", "closed", "review_requested"]
    )
    def test_an_action_that_does_not_change_the_code(self, action):
        headers, body = delivery(pull_request_payload(action=action))
        result = receive(headers, body)
        assert isinstance(result, Ignored)
        assert result.reason is IgnoreReason.UNSUPPORTED_ACTION

    def test_a_draft_pull_request(self):
        headers, body = delivery(pull_request_payload(draft=True))
        result = receive(headers, body)
        assert isinstance(result, Ignored)
        assert result.reason is IgnoreReason.DRAFT

    def test_a_closed_pull_request(self):
        headers, body = delivery(pull_request_payload(state="closed"))
        result = receive(headers, body)
        assert isinstance(result, Ignored)
        assert result.reason is IgnoreReason.CLOSED


class TestAcceptance:
    @pytest.mark.parametrize(
        "action", ["opened", "reopened", "ready_for_review", "synchronize"]
    )
    def test_every_action_that_changes_the_code(self, action):
        headers, body = delivery(pull_request_payload(action=action))
        assert isinstance(receive(headers, body), Accepted)

    def test_the_target_carries_what_an_analysis_needs(self):
        headers, body = delivery(pull_request_payload())
        result = receive(headers, body)
        assert isinstance(result, Accepted)
        assert result.target.repository == "acme/widgets"
        assert result.target.number == 42
        assert result.target.base_sha == "a" * 40
        assert result.target.head_sha == "b" * 40
        assert result.target.installation_id == 7

    def test_a_delivery_without_an_installation_still_works(self):
        payload = pull_request_payload()
        del payload["installation"]
        headers, body = delivery(payload)
        result = receive(headers, body)
        assert isinstance(result, Accepted)
        assert result.target.installation_id is None

    def test_headers_are_matched_case_insensitively(self):
        headers, body = delivery(pull_request_payload())
        lowered = {key.lower(): value for key, value in headers.items()}
        assert isinstance(receive(lowered, body), Accepted)

    def test_a_non_ascii_repository_name_still_verifies(self):
        """The body is signed as bytes; re-encoding it would break exactly here."""
        payload = pull_request_payload(repository="acmé/widgets")
        headers, body = delivery(payload)
        assert isinstance(receive(headers, body), Accepted)


class TestCheckSuiteRerun:
    def suite(
        self,
        *,
        action: str = "rerequested",
        pull_requests: list[object] | None = None,
    ) -> dict[str, object]:
        return {
            "action": action,
            "repository": {"full_name": "acme/widgets"},
            "installation": {"id": 7},
            "check_suite": {
                "pull_requests": pull_requests
                if pull_requests is not None
                else [
                    {
                        "number": 42,
                        "base": {"sha": "a" * 40},
                        "head": {"sha": "b" * 40},
                    }
                ]
            },
        }

    def test_a_rerun_reaches_an_analysis(self):
        headers, body = delivery(self.suite(), event="check_suite")
        result = receive(headers, body)
        assert isinstance(result, Accepted)
        assert result.target.number == 42

    def test_any_other_check_suite_action_is_ignored(self):
        headers, body = delivery(self.suite(action="completed"), event="check_suite")
        assert isinstance(receive(headers, body), Ignored)

    def test_a_suite_naming_no_pull_request_is_ignored(self):
        headers, body = delivery(self.suite(pull_requests=[]), event="check_suite")
        assert isinstance(receive(headers, body), Ignored)

    def test_a_suite_naming_several_is_ignored_rather_than_guessed_at(self):
        """Two open branches on one commit give no way to choose a base."""
        one = {"number": 1, "base": {"sha": "a" * 40}, "head": {"sha": "b" * 40}}
        two = {"number": 2, "base": {"sha": "c" * 40}, "head": {"sha": "b" * 40}}
        headers, body = delivery(self.suite(pull_requests=[one, two]), event="check_suite")
        assert isinstance(receive(headers, body), Ignored)

    def test_a_suite_with_no_suite_is_rejected(self):
        payload = {"action": "rerequested", "repository": {"full_name": "acme/widgets"}}
        headers, body = delivery(payload, event="check_suite")
        assert isinstance(receive(headers, body), Rejected)

    def test_a_suite_whose_pull_request_is_not_an_object_is_rejected(self):
        headers, body = delivery(self.suite(pull_requests=["42"]), event="check_suite")
        assert isinstance(receive(headers, body), Rejected)
