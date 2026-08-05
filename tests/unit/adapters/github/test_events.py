"""The target, and what it refuses to be built from.

Validation lives at the edge so that nothing downstream has to ask whether a
repository name is really ``owner/name``. Everything here is that contract.
"""

from __future__ import annotations

import pytest

from veritas.adapters.github.events import ANALYSED_ACTIONS, PullRequestTarget
from veritas.shared.errors import DomainValidationError


def target(**overrides) -> PullRequestTarget:
    fields = {
        "repository": "acme/widgets",
        "number": 42,
        "base_sha": "a" * 40,
        "head_sha": "b" * 40,
    }
    return PullRequestTarget(**{**fields, **overrides})


class TestPullRequestTarget:
    def test_it_splits_the_repository(self):
        assert target().owner == "acme"
        assert target().name == "widgets"

    def test_it_renders_the_comparison_it_describes(self):
        assert str(target()) == f"acme/widgets#42 ({'a' * 40}..{'b' * 40})"

    @pytest.mark.parametrize("repository", ["widgets", "acme/", "/widgets", "a/b/c", ""])
    def test_a_repository_that_is_not_owner_slash_name_is_refused(self, repository):
        with pytest.raises(DomainValidationError):
            target(repository=repository)

    @pytest.mark.parametrize("number", [0, -1])
    def test_a_number_that_is_not_a_pull_request_is_refused(self, number):
        with pytest.raises(DomainValidationError):
            target(number=number)

    @pytest.mark.parametrize("field", ["base_sha", "head_sha"])
    def test_an_empty_revision_is_refused(self, field):
        with pytest.raises(DomainValidationError):
            target(**{field: "  "})

    def test_an_installation_is_optional(self):
        assert target().installation_id is None
        assert target(installation_id=7).installation_id == 7


class TestAnalysedActions:
    def test_only_actions_that_change_the_code_are_listed(self):
        assert {"opened", "reopened", "ready_for_review", "synchronize"} == ANALYSED_ACTIONS

    @pytest.mark.parametrize("action", ["labeled", "edited", "closed", "assigned"])
    def test_an_action_that_leaves_the_head_commit_alone_is_absent(self, action):
        assert action not in ANALYSED_ACTIONS
