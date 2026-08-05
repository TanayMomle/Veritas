"""Rewrite the golden snapshots from the current implementation.

Run it, then **read the diff**. A snapshot that changes without an intended
change to extraction, comparison or verification is the regression the snapshots
exist to catch, and regenerating without looking turns the net into a rubber
stamp::

    .venv/Scripts/python -m tests.regenerate_golden
"""

from __future__ import annotations

import sys

from tests.documents import kitchen_sink_claims, near_miss_claims
from tests.golden import (
    DOCS_GOLDEN_ROOT,
    VERIFICATION_GOLDEN_ROOT,
    changes_json,
    claims_json,
    diagnostics_json,
    findings_json,
    symbols_json,
    write_golden,
)
from tests.parsing import fixture_table
from tests.verification import guide_findings, hazards_findings
from veritas.analysis.code import SemanticDiffer

SYMBOLS_SNAPSHOT = "kitchen_sink.symbols.json"
CHANGES_SNAPSHOT = "kitchen_sink.changes.json"
CLAIMS_SNAPSHOT = "kitchen_sink.claims.json"
EXTRACTION_DIAGNOSTICS_SNAPSHOT = "kitchen_sink.diagnostics.json"
NEAR_MISS_SNAPSHOT = "near_misses.claims.json"
GUIDE_FINDINGS_SNAPSHOT = "guide.findings.json"
HAZARD_FINDINGS_SNAPSHOT = "hazards.findings.json"


def main() -> int:
    """Regenerate every snapshot and report where each was written."""
    base = fixture_table("kitchen_sink.py", revision="base")
    head = fixture_table("kitchen_sink_after.py", revision="head")

    write_golden(SYMBOLS_SNAPSHOT, symbols_json(base))
    write_golden(CHANGES_SNAPSHOT, changes_json(SemanticDiffer().diff(base, head)))

    claims = kitchen_sink_claims()
    write_golden(CLAIMS_SNAPSHOT, claims_json(claims), root=DOCS_GOLDEN_ROOT)
    write_golden(
        EXTRACTION_DIAGNOSTICS_SNAPSHOT, diagnostics_json(claims), root=DOCS_GOLDEN_ROOT
    )
    write_golden(NEAR_MISS_SNAPSHOT, claims_json(near_miss_claims()), root=DOCS_GOLDEN_ROOT)

    guide = guide_findings()
    hazards = hazards_findings()
    write_golden(GUIDE_FINDINGS_SNAPSHOT, findings_json(guide), root=VERIFICATION_GOLDEN_ROOT)
    write_golden(
        HAZARD_FINDINGS_SNAPSHOT, findings_json(hazards), root=VERIFICATION_GOLDEN_ROOT
    )

    sys.stdout.write(f"wrote {SYMBOLS_SNAPSHOT} ({len(base)} symbols)\n")
    sys.stdout.write(f"wrote {CHANGES_SNAPSHOT}\n")
    sys.stdout.write(f"wrote {CLAIMS_SNAPSHOT} ({len(claims.claims)} claims)\n")
    sys.stdout.write(f"wrote {EXTRACTION_DIAGNOSTICS_SNAPSHOT}\n")
    sys.stdout.write(f"wrote {NEAR_MISS_SNAPSHOT}\n")
    sys.stdout.write(f"wrote {GUIDE_FINDINGS_SNAPSHOT} ({len(guide)} findings)\n")
    sys.stdout.write(
        f"wrote {HAZARD_FINDINGS_SNAPSHOT} ({len(hazards)} findings, "
        f"{len(hazards.broken)} broken)\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
