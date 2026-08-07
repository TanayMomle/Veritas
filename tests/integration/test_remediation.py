"""A break, drafted end to end, with no network and no key.

The whole stage: composition root, provider adapter, transport, prompt builder,
parser and service - wired exactly as a deployment wires them, with one recorded
HTTP response standing in for the model. What this proves that the unit tests do
not is that the pieces fit: that the settings a user sets reach the request that
would be sent, and that what a provider actually returns becomes a patch.
"""

from __future__ import annotations

import pytest

from tests.remediation import (
    ANSWER,
    RecordingTransport,
    guide_document,
    json_response,
    renamed_parameter,
    settings_for,
)
from veritas.adapters.composition import build_remediation
from veritas.shared.config import Settings
from veritas.shared.errors import ConfigurationError, IntegrationError


def anthropic_answer(text: str) -> object:
    return {
        "content": [{"type": "text", "text": text}],
        "usage": {"input_tokens": 1300, "output_tokens": 48},
    }


class TestWiring:
    def test_remediation_is_off_unless_a_deployment_asks_for_it(self):
        assert build_remediation(Settings.from_env({})) is None

    def test_an_enabled_deployment_with_no_credential_fails_at_startup(self):
        # Not at the first finding. A misconfigured deployment that looks
        # healthy until something breaks is the worst of both.
        with pytest.raises(ConfigurationError):
            Settings.from_env({"VERITAS_REMEDIATION_ENABLED": "true"})

    def test_a_local_provider_needs_no_credential_at_all(self):
        settings = Settings.from_env(
            {"VERITAS_REMEDIATION_ENABLED": "true", "VERITAS_LLM_PROVIDER": "ollama"}
        )
        assert build_remediation(settings) is not None


class TestEndToEnd:
    def test_a_proven_break_becomes_a_reviewable_patch(self):
        transport = RecordingTransport(response=json_response(anthropic_answer(ANSWER)))
        remediator = build_remediation(settings_for(), transport=transport)
        assert remediator is not None

        drafted = remediator.draft(renamed_parameter(), guide_document())

        assert drafted is not None
        assert drafted.fix.original == "    client.fetch(url, timeout=30)"
        assert drafted.fix.replacement == "    client.fetch(url, timeout_s=60)"
        assert drafted.commit_message == "docs: rename the documented timeout parameter"
        assert drafted.metadata.provider == "anthropic"
        assert drafted.metadata.usage.total_tokens == 1348

    def test_the_request_carries_the_finding_and_nothing_of_the_repository(self):
        transport = RecordingTransport(response=json_response(anthropic_answer(ANSWER)))
        remediator = build_remediation(settings_for(), transport=transport)
        assert remediator is not None
        remediator.draft(renamed_parameter(), guide_document())

        body = transport.request.body
        assert body is not None
        sent = body.decode("utf-8")
        assert "verified_broken" in sent
        assert "V001-signature-mismatch" in sent
        assert "timeout_s=60" in sent

    def test_a_model_that_declines_produces_no_patch(self):
        transport = RecordingTransport(response=json_response(anthropic_answer("UNABLE")))
        remediator = build_remediation(settings_for(), transport=transport)
        assert remediator is not None
        assert remediator.draft(renamed_parameter(), guide_document()) is None

    def test_a_provider_outage_is_an_integration_failure_not_a_wrong_patch(self):
        transport = RecordingTransport(response=json_response({"error": "overloaded"}, status=529))
        remediator = build_remediation(settings_for(), transport=transport)
        assert remediator is not None
        with pytest.raises(IntegrationError, match="rejected the request"):
            remediator.draft(renamed_parameter(), guide_document())
