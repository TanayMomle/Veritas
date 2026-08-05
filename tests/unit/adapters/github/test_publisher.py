"""Delivery, and the two promises that decide whether a bot survives a week.

**A human's comment is never touched.** Not edited, not deleted, not counted.
The only evidence of authorship that survives a token change is the fingerprint
marker in the body, so that is what decides - and a comment without one is
invisible to every code path here.

**A finding is commented on once.** The second push, the rebase, the unrelated
edit above the line: none of them may produce a second copy. That is what the
fingerprint excluding line numbers buys, and these are the tests that spend it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import PurePosixPath

import pytest

from tests.factories import make_report
from tests.github import (
    TARGET,
    RecordingGitHubClient,
    golden_outcome,
    human_comment,
    removed_constant,
    renamed_parameter,
    veritas_comment,
)
from veritas.adapters.github.checks import CheckConclusion
from veritas.adapters.github.client import ExistingComment, GitHubClient
from veritas.adapters.github.publisher import PublishOutcome, PullRequestPublisher
from veritas.adapters.github.review import CommentSurface, body_for
from veritas.analysis.diagnostics import Diagnostic
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.core.models import Finding, SourceLocation
from veritas.shared.errors import PublishError

GUIDE = PurePosixPath("docs/guide.md")
README = PurePosixPath("README.md")

#: The lines the fixture findings sit on: ``docs/guide.md:42``, ``README.md:7``.
GUIDE_SURFACE: CommentSurface = {GUIDE: frozenset({42})}
BOTH_SURFACE: CommentSurface = {GUIDE: frozenset({42}), README: frozenset({7})}


def outcome(*findings: Finding, diagnostics: Sequence[Diagnostic] = ()) -> AnalysisOutcome:
    return AnalysisOutcome(
        report=make_report(findings=findings), diagnostics=tuple(diagnostics)
    )


def publish(
    client: GitHubClient,
    *findings: Finding,
    surface: CommentSurface | None = GUIDE_SURFACE,
    diagnostics: Sequence[Diagnostic] = (),
) -> PublishOutcome:
    return PullRequestPublisher(client=client).publish(
        TARGET, outcome(*findings, diagnostics=diagnostics), surface=surface
    )


class TestFirstDelivery:
    def test_a_finding_inside_the_diff_becomes_a_comment(self):
        client = RecordingGitHubClient()
        finding = renamed_parameter()
        result = publish(client, finding)
        assert result.posted == (finding.fingerprint,)
        assert [item.path for item in client.posted] == ["docs/guide.md"]

    def test_the_comment_carries_the_finding_verbatim(self):
        client = RecordingGitHubClient()
        finding = renamed_parameter()
        publish(client, finding)
        assert client.posted[0].body == body_for(finding)

    def test_every_comment_arrives_in_one_review(self):
        client = RecordingGitHubClient()
        publish(client, renamed_parameter(), removed_constant(), surface=BOTH_SURFACE)
        assert len(client.reviews) == 1
        assert len(client.posted) == 2

    def test_a_check_run_is_always_created(self):
        client = RecordingGitHubClient()
        result = publish(client, renamed_parameter())
        assert len(client.check_runs) == 1
        assert client.check_runs[0].conclusion is CheckConclusion.FAILURE
        assert result.check_run_id == client.next_check_run_id

    def test_nothing_to_say_still_produces_a_check_run(self):
        client = RecordingGitHubClient()
        publish(client)
        assert client.check_runs[0].conclusion is CheckConclusion.SUCCESS
        assert client.reviews == []

    def test_no_review_is_posted_when_there_is_nothing_to_comment_on(self):
        """A review with no comments is a notification about nothing."""
        client = RecordingGitHubClient()
        publish(client, removed_constant(), surface=GUIDE_SURFACE)
        assert client.reviews == []

    def test_only_actionable_findings_are_published(self):
        """An abstention is the coverage record, not a request to change anything."""
        client = RecordingGitHubClient()
        outcome_with_gaps = golden_outcome()
        PullRequestPublisher(client=client).publish(
            TARGET, outcome_with_gaps, surface=BOTH_SURFACE
        )
        assert len(client.posted) == len(outcome_with_gaps.report.actionable)


class TestTheReviewSurface:
    def test_a_finding_outside_the_diff_goes_to_the_summary(self):
        client = RecordingGitHubClient()
        elsewhere = removed_constant()
        result = publish(client, elsewhere, surface=GUIDE_SURFACE)
        assert result.summarised == (elsewhere.fingerprint,)
        assert elsewhere.fingerprint in client.check_runs[0].text

    def test_an_unknown_diff_summarises_everything_rather_than_guessing(self):
        """GitHub rejects a comment outside the diff, and one rejection fails all."""
        client = RecordingGitHubClient()
        result = publish(client, renamed_parameter(), surface=None)
        assert client.reviews == []
        assert len(result.summarised) == 1

    def test_findings_are_split_rather_than_dropped(self):
        client = RecordingGitHubClient()
        inside, outside = renamed_parameter(), removed_constant()
        result = publish(client, inside, outside, surface=GUIDE_SURFACE)
        assert result.posted == (inside.fingerprint,)
        assert result.summarised == (outside.fingerprint,)

    def test_a_changed_file_whose_hunks_miss_the_claim_is_summarised(self):
        """One rejected comment fails the whole review, so this must not be posted."""
        client = RecordingGitHubClient()
        finding = renamed_parameter()
        result = publish(client, finding, surface={GUIDE: frozenset({100, 101})})
        assert result.posted == ()
        assert result.summarised == (finding.fingerprint,)
        assert client.reviews == []


def already_posted(finding: Finding) -> ExistingComment:
    """Return the comment a previous run of ``finding`` would have left behind."""
    return replace(veritas_comment(finding.fingerprint), body=body_for(finding))


class TestIdempotency:
    def test_a_second_run_posts_nothing(self):
        finding = renamed_parameter()
        client = RecordingGitHubClient(comments=[already_posted(finding)])
        result = publish(client, finding)
        assert result.unchanged == (finding.fingerprint,)
        assert result.posted == ()
        assert client.reviews == []
        assert client.updates == []

    def test_a_finding_that_moved_down_the_page_is_still_the_same_comment(self):
        """A rebase shifts every line. The identity excludes them for this."""
        finding = renamed_parameter()
        client = RecordingGitHubClient(comments=[already_posted(finding)])
        moved = replace(
            finding,
            claim=replace(finding.claim, location=SourceLocation.at("docs/guide.md", 900)),
        )
        result = publish(client, moved, surface={GUIDE: frozenset({42, 900})})
        assert result.posted == ()
        assert result.unchanged == (finding.fingerprint,)

    def test_a_finding_whose_explanation_changed_is_edited_in_place(self):
        finding = renamed_parameter()
        stale = veritas_comment(finding.fingerprint, identifier=55, body="an older explanation")
        client = RecordingGitHubClient(comments=[stale])
        result = publish(client, finding)
        assert result.updated == (finding.fingerprint,)
        assert client.updates == [(55, body_for(finding))]
        assert client.reviews == []

    def test_a_new_finding_beside_an_existing_one_posts_only_itself(self):
        known, fresh = renamed_parameter(), removed_constant()
        client = RecordingGitHubClient(comments=[already_posted(known)])
        result = publish(client, known, fresh, surface=BOTH_SURFACE)
        assert result.posted == (fresh.fingerprint,)
        assert result.unchanged == (known.fingerprint,)
        assert [item.fingerprint for item in client.posted] == [fresh.fingerprint]

    def test_a_duplicate_marker_is_matched_once(self):
        finding = renamed_parameter()
        body = body_for(finding)
        client = RecordingGitHubClient(
            comments=[
                replace(veritas_comment(finding.fingerprint, identifier=1), body=body),
                replace(veritas_comment(finding.fingerprint, identifier=2), body=body),
            ]
        )
        result = publish(client, finding)
        assert result.unchanged == (finding.fingerprint,)
        assert client.updates == []


class TestHumanComments:
    def test_a_comment_with_no_marker_is_never_edited(self):
        client = RecordingGitHubClient(comments=[human_comment()])
        publish(client, renamed_parameter())
        assert client.updates == []

    def test_a_person_quoting_the_finding_does_not_suppress_it(self):
        """The marker decides, not the text. Only the marker is stripped here."""
        finding = renamed_parameter()
        quoted = "\n".join(
            line for line in body_for(finding).splitlines() if not line.startswith("<!--")
        )
        client = RecordingGitHubClient(comments=[human_comment(body=quoted)])
        result = publish(client, finding)
        assert result.posted == (finding.fingerprint,)
        assert client.updates == []

    def test_a_human_comment_beside_ours_is_ignored_entirely(self):
        finding = renamed_parameter()
        client = RecordingGitHubClient(
            comments=[
                human_comment(identifier=900),
                veritas_comment(finding.fingerprint, identifier=901, body="an older explanation"),
                human_comment(identifier=902, body="I disagree"),
            ]
        )
        publish(client, finding)
        assert [identifier for identifier, _ in client.updates] == [901]

    def test_text_that_merely_mentions_the_marker_is_not_ours(self):
        finding = renamed_parameter()
        quoted = human_comment(body=f"why did veritas:fingerprint:{finding.fingerprint} fire?")
        client = RecordingGitHubClient(comments=[quoted])
        assert publish(client, finding).posted == (finding.fingerprint,)
        assert client.updates == []


class TestLifecycle:
    def test_starting_announces_an_unfinished_run(self):
        client = RecordingGitHubClient()
        identifier = PullRequestPublisher(client=client).start(TARGET)
        assert identifier == client.next_check_run_id
        assert client.check_runs[0].conclusion is None

    def test_failing_an_announced_run_amends_it(self):
        client = RecordingGitHubClient()
        PullRequestPublisher(client=client).fail(TARGET, "git is absent", check_run_id=5)
        assert client.completed == [(5, client.completed[0][1])]
        assert client.completed[0][1].conclusion is CheckConclusion.CANCELLED

    def test_failing_before_a_run_existed_creates_one(self):
        client = RecordingGitHubClient()
        PullRequestPublisher(client=client).fail(TARGET, "git is absent", check_run_id=None)
        assert client.check_runs[0].conclusion is CheckConclusion.CANCELLED

    def test_a_forge_that_refuses_is_not_swallowed(self):
        class Refusing(RecordingGitHubClient):
            def create_check_run(self, target, request):
                del target, request
                raise PublishError("no")

        with pytest.raises(PublishError):
            publish(Refusing(), renamed_parameter())
