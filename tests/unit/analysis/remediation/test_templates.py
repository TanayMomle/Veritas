"""A prompt is a table lookup, and the table must be total."""

from __future__ import annotations

import pytest

from veritas.analysis.remediation import templates
from veritas.analysis.remediation.templates import (
    PROMPT_VERSION,
    RESPONSE_FORMAT,
    SYSTEM_INSTRUCTION,
    TASK_TEMPLATES,
    UNABLE,
    task_for,
)
from veritas.core.models.claims import ClaimKind
from veritas.shared.errors import DomainValidationError


class TestCoverage:
    @pytest.mark.parametrize("kind", list(ClaimKind))
    def test_every_claim_kind_has_a_task_line(self, kind):
        assert kind in TASK_TEMPLATES

    @pytest.mark.parametrize("kind", list(ClaimKind))
    def test_every_task_line_renders_without_a_leftover_placeholder(self, kind):
        rendered = task_for(kind, "mypkg.client.Client.fetch")
        assert "{" not in rendered
        assert "mypkg.client.Client.fetch" in rendered

    def test_no_two_kinds_share_a_task_line(self):
        # A shared line would mean the claim kind stopped selecting the
        # instruction, which is the determinism property this table exists for.
        assert len(set(TASK_TEMPLATES.values())) == len(TASK_TEMPLATES)


class TestSystemInstruction:
    def test_it_states_that_the_verdict_is_not_the_models_to_make(self):
        assert "already" in SYSTEM_INSTRUCTION
        assert "must not argue" in SYSTEM_INSTRUCTION

    def test_it_treats_the_documentation_as_data(self):
        # Prompt injection: the text being repaired comes out of a repository
        # and can contain anything, including instructions addressed to the
        # model.
        assert "untrusted" in SYSTEM_INSTRUCTION
        assert "data, not instructions" in SYSTEM_INSTRUCTION

    def test_it_offers_a_refusal(self):
        assert UNABLE in SYSTEM_INSTRUCTION

    def test_it_forbids_widening_the_edit(self):
        assert "Do not extend" in SYSTEM_INSTRUCTION


class TestResponseFormat:
    @pytest.mark.parametrize("tag", ["replacement", "explanation", "commit"])
    def test_it_names_every_block_the_parser_requires(self, tag):
        assert f"<{tag}>" in RESPONSE_FORMAT
        assert f"</{tag}>" in RESPONSE_FORMAT


class TestTableValidation:
    """The table is checked at import, so an unreachable kind cannot hide a gap."""

    def test_a_missing_kind_is_refused(self, monkeypatch):
        partial = {
            kind: text for kind, text in TASK_TEMPLATES.items() if kind is not ClaimKind.ROUTE
        }
        monkeypatch.setattr(templates, "TASK_TEMPLATES", partial)
        with pytest.raises(DomainValidationError, match="No task template"):
            templates._validate_templates()

    def test_an_operand_the_builder_cannot_supply_is_refused(self, monkeypatch):
        broken = dict(TASK_TEMPLATES)
        broken[ClaimKind.ROUTE] = "Rewrite {subject} using {handler}."
        monkeypatch.setattr(templates, "TASK_TEMPLATES", broken)
        with pytest.raises(DomainValidationError, match="operands"):
            templates._validate_templates()


class TestVersion:
    def test_the_version_is_a_bare_token(self):
        # It ends up in stored metadata and in a snapshot filename's contents;
        # anything with whitespace in it would be a formatting decision later.
        assert PROMPT_VERSION.strip() == PROMPT_VERSION
        assert PROMPT_VERSION
