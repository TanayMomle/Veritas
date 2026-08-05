"""What a comment says, and everything it is not allowed to say.

Two properties are load-bearing.

**Every field traces to a model attribute.** A renderer that computed a verdict,
picked a severity or wrote a sentence of its own would be a second engine, and
the two would disagree on exactly the run where it mattered. The tests below
assert the mapping rather than the prose.

**The fingerprint marker is present and stable.** It is the only thing that
distinguishes a Veritas comment from a human's, and the only thing that stops a
second push from posting the same finding again.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import PurePosixPath

import pytest

from tests.factories import make_claim, make_evidence, make_finding
from tests.github import COMMENT_SNAPSHOT, read_snapshot, renamed_parameter
from veritas.adapters.github.review import (
    CommentSurface,
    ReviewRenderer,
    body_for,
    fingerprint_of,
    marker_for,
)
from veritas.core.models import (
    ChangeKind,
    Finding,
    SemanticChange,
    Severity,
    SourceLocation,
    Verdict,
)


def broken(**overrides) -> Finding:
    """Return the shared break about a renamed parameter, optionally altered."""
    return replace(renamed_parameter(), **overrides) if overrides else renamed_parameter()


def _claim_line(body: str) -> str:
    """Return the one line of a comment that quotes the documentation."""
    return next(line for line in body.splitlines() if line.startswith("- **Claim:**"))


def _change(*, before: str | None = None, after: str | None = None) -> SemanticChange:
    """Return a change with whichever sides the caller wants populated."""
    return SemanticChange(
        kind=ChangeKind.DEFAULT_CHANGED,
        qualified_name="mypkg.client.fetch",
        location=SourceLocation.at("src/mypkg/client.py", 1),
        target="timeout",
        before=before,
        after=after,
    )


class TestTheMarker:
    def test_a_body_carries_the_finding_it_is_about(self):
        finding = broken()
        assert fingerprint_of(body_for(finding)) == finding.fingerprint

    def test_a_human_comment_claims_no_fingerprint(self):
        assert fingerprint_of("Looks fine to me.") is None

    def test_merely_mentioning_veritas_is_not_a_marker(self):
        assert fingerprint_of("veritas:fingerprint:abc123 is a thing I typed") is None

    def test_the_marker_is_invisible_in_rendered_markdown(self):
        assert marker_for("abc123").startswith("<!--")
        assert marker_for("abc123").endswith("-->")

    def test_it_does_not_move_when_the_line_does(self):
        """A rebase shifts every line; the identity must survive it."""
        here = renamed_parameter()
        moved = replace(
            here,
            claim=replace(here.claim, location=SourceLocation.at("docs/guide.md", 500)),
        )
        assert fingerprint_of(body_for(here)) == fingerprint_of(body_for(moved))


class TestTheBody:
    def test_it_names_the_rule_the_verdict_and_the_severity(self):
        body = body_for(broken())
        assert "V001-signature-mismatch" in body
        assert "verified broken" in body
        assert "high" in body

    def test_it_quotes_the_claim(self):
        assert "client.fetch(url, timeout=30)" in body_for(broken())

    def test_it_cites_the_code_with_a_location(self):
        body = body_for(broken())
        assert "documented" in body
        assert "src/mypkg/client.py:88" in body

    def test_it_names_the_edit_that_caused_the_contradiction(self):
        body = body_for(broken())
        assert "parameter_renamed: mypkg.client.Client.fetch.timeout" in body
        assert "timeout_s" in body

    def test_a_full_scan_finding_simply_has_no_reason_line(self):
        body = body_for(broken(changes=()))
        assert "**Reason:**" not in body
        assert "**Claim:**" in body

    def test_a_change_with_only_an_after_reads_as_an_arrival(self):
        assert "(→ `30`)" in body_for(broken(changes=(_change(after="30"),)))

    def test_a_change_with_only_a_before_reads_as_a_departure(self):
        assert "(`30` →)" in body_for(broken(changes=(_change(before="30"),)))

    def test_a_change_with_neither_side_renders_the_kind_alone(self):
        body = body_for(broken(changes=(_change(),)))
        assert "**Reason:**" in body
        assert "→" not in body

    def test_one_sided_evidence_is_rendered_as_a_summary(self):
        finding = make_finding(evidence=(make_evidence(summary="nothing resolves this name"),))
        assert "nothing resolves this name" in body_for(finding)

    def test_an_abstention_renders_without_evidence(self):
        finding = make_finding(
            verdict=Verdict.UNVERIFIABLE,
            severity=Severity.LOW,
            rule_id="V000-unverifiable",
            evidence=(),
        )
        body = body_for(finding)
        assert "unverifiable" in body
        assert "**Evidence:**" not in body

    @pytest.mark.parametrize("verdict", list(Verdict))
    def test_every_verdict_has_a_label(self, verdict):
        finding = make_finding(
            verdict=verdict,
            evidence=(make_evidence(),) if verdict is Verdict.VERIFIED_BROKEN else (),
        )
        assert body_for(finding)


class TestUntrustedText:
    """Documentation is arbitrary text about to be posted on a public page."""

    def test_a_backtick_cannot_break_out_of_the_code_span(self):
        finding = make_finding(claim=make_claim(raw_text="run `veritas` now"))
        line = _claim_line(body_for(finding))
        assert line.startswith("- **Claim:** ``")
        assert line.endswith("``")
        assert "run `veritas` now" in line

    def test_a_fence_grows_past_the_longest_run_in_the_content(self):
        finding = make_finding(claim=make_claim(raw_text="a ``b`` c"))
        assert "```a ``b`` c```" in _claim_line(body_for(finding))

    def test_content_that_begins_or_ends_with_a_backtick_is_padded(self):
        finding = make_finding(claim=make_claim(raw_text="`x`"))
        assert "`` `x` ``" in _claim_line(body_for(finding))

    def test_a_newline_in_a_message_cannot_start_a_markdown_block(self):
        """Whitespace is collapsed, so injected text cannot become a list item."""
        finding = make_finding(message="broken\n\n- **Reason:** invented")
        lines = body_for(finding).splitlines()
        assert not any(line.startswith("- **Reason:**") for line in lines)

    def test_an_empty_value_is_marked_rather_than_rendered_as_nothing(self):
        change = SemanticChange(
            kind=ChangeKind.DEFAULT_CHANGED,
            qualified_name="mypkg.client.fetch",
            location=SourceLocation.at("src/mypkg/client.py", 1),
            target="timeout",
            before="",
            after="30",
        )
        assert "*(empty)*" in body_for(broken(changes=(change,)))


class TestComments:
    def test_a_comment_lands_on_the_claim_it_is_about(self):
        comment = ReviewRenderer().comments([broken()])[0]
        assert comment.path == "docs/guide.md"
        assert comment.line == 42

    def test_the_fingerprint_is_lifted_out_of_the_body(self):
        finding = broken()
        comment = ReviewRenderer().comments([finding])[0]
        assert comment.fingerprint == finding.fingerprint
        assert marker_for(finding.fingerprint) in comment.body

    def test_a_finding_in_another_file_is_left_for_the_summary(self):
        surface = {PurePosixPath("src/mypkg/client.py"): frozenset({1, 2, 3})}
        assert ReviewRenderer().comments([broken()], surface=surface) == ()

    def test_a_finding_in_a_changed_file_but_an_unchanged_hunk_is_too(self):
        """The rejection that would otherwise fail the entire review."""
        surface = {PurePosixPath("docs/guide.md"): frozenset({100, 101})}
        assert ReviewRenderer().comments([broken()], surface=surface) == ()

    def test_a_finding_inside_a_hunk_is_rendered(self):
        surface = {PurePosixPath("docs/guide.md"): frozenset({42})}
        assert len(ReviewRenderer().comments([broken()], surface=surface)) == 1

    def test_a_file_in_the_diff_with_no_head_lines_carries_nothing(self):
        """A pure deletion has no line at head to attach a comment to."""
        surface: CommentSurface = {PurePosixPath("docs/guide.md"): frozenset()}
        assert ReviewRenderer().comments([broken()], surface=surface) == ()

    def test_the_comment_lands_on_the_touched_line_within_the_claim(self):
        """A claim spans lines; only some of them may be inside the hunk."""
        finding = broken()
        spanning = replace(
            finding,
            claim=replace(
                finding.claim,
                location=SourceLocation(path=PurePosixPath("docs/guide.md"), start_line=40,
                                        end_line=44),
            ),
        )
        surface = {PurePosixPath("docs/guide.md"): frozenset({43, 44})}
        assert ReviewRenderer().comments([spanning], surface=surface)[0].line == 43

    def test_no_restriction_renders_everything(self):
        assert len(ReviewRenderer().comments([broken(), make_finding()])) == 2

    def test_the_order_of_the_report_is_preserved_rather_than_recomputed(self):
        first, second = broken(), make_finding()
        rendered = ReviewRenderer().comments([first, second])
        assert [item.fingerprint for item in rendered] == [
            first.fingerprint,
            second.fingerprint,
        ]


class TestTheGoldenComment:
    def test_the_rendering_is_what_it_was(self):
        assert body_for(renamed_parameter()) == read_snapshot(COMMENT_SNAPSHOT)
