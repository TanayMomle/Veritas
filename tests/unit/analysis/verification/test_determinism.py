"""Same input, same findings - byte for byte, run after run.

Determinism is what makes the golden snapshots a regression net rather than a
source of noise, and what lets a pull-request comment be updated on the third
push instead of duplicated. It is tested rather than asserted, because the ways
to lose it are all quiet: a set iterated, a dictionary ordered by insertion, a
hash that changes with the process.
"""

from __future__ import annotations

import json
import subprocess
import sys

from tests.golden import findings_json
from tests.verification import (
    API_PATH,
    CLIENT_PATH,
    GUIDE_PATH,
    build_context,
    engine,
    fixture_source,
    guide_context,
    guide_findings,
    hazards_findings,
)
from veritas.analysis.verification import VerificationResult
from veritas.core.models import AnalysisContext, ClaimSet


def serialise(result: VerificationResult) -> str:
    return json.dumps(findings_json(result), indent=2, ensure_ascii=False)


class TestRepeatedRuns:
    def test_two_passes_over_one_context_are_identical(self):
        context = guide_context()
        first = engine().verify(context)
        second = engine().verify(context)
        assert serialise(first) == serialise(second)

    def test_rebuilding_the_corpus_from_source_changes_nothing(self):
        assert serialise(guide_findings()) == serialise(guide_findings())
        assert serialise(hazards_findings()) == serialise(hazards_findings())

    def test_a_fresh_interpreter_produces_the_same_bytes(self):
        """Guards against anything that depends on hash randomisation.

        A ``set`` iterated into a message, or a value whose ``repr`` varies with
        ``PYTHONHASHSEED``, survives every in-process check and fails here.
        """
        script = (
            "import json;"
            "from tests.golden import findings_json;"
            "from tests.verification import guide_findings;"
            "print(json.dumps(findings_json(guide_findings()), sort_keys=True))"
        )
        runs = [
            subprocess.run(  # noqa: S603 - fixed argv, no shell, no user input
                [sys.executable, "-c", script],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            for _ in range(2)
        ]
        assert runs[0] == runs[1]
        assert json.loads(runs[0])


class TestOrderIndependence:
    def test_the_order_claims_arrive_in_does_not_change_the_output(self):
        context = guide_context()
        reversed_claims = AnalysisContext(
            symbols=context.symbols,
            claims=ClaimSet(claims=tuple(reversed(context.claims.claims))),
            changes=context.changes,
            base_symbols=context.base_symbols,
        )
        assert serialise(engine().verify(reversed_claims)) == serialise(engine().verify(context))


class TestFingerprints:
    def test_a_finding_keeps_its_identity_when_unrelated_lines_shift(self):
        """A rebase moves every line down; the same finding must not duplicate."""
        files = {
            CLIENT_PATH: fixture_source("client_after.py"),
            API_PATH: fixture_source("api_after.py"),
            GUIDE_PATH: fixture_source("guide.md"),
        }
        base = {
            CLIENT_PATH: fixture_source("client_before.py"),
            API_PATH: fixture_source("api_before.py"),
            GUIDE_PATH: fixture_source("guide.md"),
        }
        shifted = dict(files)
        shifted[GUIDE_PATH] = "<!-- a new banner -->\n\n" + files[GUIDE_PATH]

        original = engine().verify(build_context(files, base))
        moved = engine().verify(build_context(shifted, base))

        readme = "docs/guide.md"
        before = {
            finding.fingerprint
            for finding in original
            if str(finding.claim.location.path) == readme
        }
        after = {
            finding.fingerprint for finding in moved if str(finding.claim.location.path) == readme
        }
        assert before == after
