"""The verification snapshot: every finding, and everything that justifies it.

This is the net. It fails when a verdict changes, when a message changes, when a
citation moves, when the diff a finding cites changes, and when a fingerprint
changes - which is to say, whenever the engine's output changes at all.

Regenerating it is a separate, deliberate act::

    .venv/Scripts/python -m tests.regenerate_golden

A snapshot that moved without an intended change to this layer is the regression
the snapshot exists to catch.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from tests.golden import VERIFICATION_GOLDEN_ROOT, findings_json, read_golden
from tests.regenerate_golden import GUIDE_FINDINGS_SNAPSHOT
from tests.verification import guide_findings
from veritas.analysis.verification import DEFAULT_RULES
from veritas.analysis.verification.findings import UNVERIFIABLE_RULE_ID
from veritas.core.models import Verdict


def recorded() -> Sequence[dict[str, Any]]:
    return read_golden(GUIDE_FINDINGS_SNAPSHOT, root=VERIFICATION_GOLDEN_ROOT)


class TestSnapshot:
    def test_the_findings_match_the_recorded_ones(self):
        assert findings_json(guide_findings()) == list(recorded())

    def test_the_snapshot_is_not_vacuous(self):
        entries = recorded()
        verdicts = {entry["verdict"] for entry in entries}
        assert len(entries) > 20
        assert verdicts == {
            Verdict.VERIFIED_BROKEN.value,
            Verdict.VERIFIED_CONSISTENT.value,
            Verdict.UNVERIFIABLE.value,
        }


class TestWhatTheCorpusProves:
    def test_every_break_cites_code(self):
        for finding in guide_findings().broken:
            assert finding.evidence, finding.rule_id
            assert all(item.location for item in finding.evidence)

    def test_the_headline_finding_is_the_one_the_readme_promises(self):
        found = next(
            finding
            for finding in guide_findings().broken
            if finding.rule_id == "V001-signature-mismatch"
        )
        assert found.message == (
            "Parameter timeout of mypkg.client.Client.fetch was renamed to timeout_s."
        )
        assert found.changes[0].before == "timeout"
        assert found.changes[0].after == "timeout_s"

    def test_a_state_only_break_carries_no_change(self):
        found = next(
            finding
            for finding in guide_findings().broken
            if finding.claim.target == "verify"
        )
        assert found.changes == ()
        assert found.evidence[0].expected == "verify"

    def test_every_rule_that_ships_is_exercised_by_the_corpus(self):
        fired = {finding.rule_id for finding in guide_findings()} - {UNVERIFIABLE_RULE_ID}
        expected = {rule.rule_id for rule in DEFAULT_RULES}
        # V004 and V005 reach the corpus; V000 is the engine's own. Any rule that
        # never fires here has no end-to-end coverage at all.
        assert expected - fired == set()

    def test_unverifiable_findings_record_the_gaps_rather_than_hiding_them(self):
        messages = [finding.message for finding in guide_findings().unverifiable]
        assert any("declares no route at all" in message for message in messages)
        assert any("carries that finding" in message for message in messages)
        assert any("no return annotation" in message for message in messages)
