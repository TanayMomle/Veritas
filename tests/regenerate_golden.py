"""Rewrite the golden snapshots from the current implementation.

Run it, then **read the diff**. A snapshot that changes without an intended
change to extraction, comparison or verification is the regression the snapshots
exist to catch, and regenerating without looking turns the net into a rubber
stamp::

    .venv/Scripts/python -m tests.regenerate_golden
"""

from __future__ import annotations

import sys

from tests.api import write_snapshot as write_api_snapshot
from tests.cli import (
    DEMO_REPOSITORY,
    REPORT_JSON_SNAPSHOT,
    REPORT_TEXT_SNAPSHOT,
    analyse,
    write_snapshot,
)
from tests.documents import kitchen_sink_claims, near_miss_claims
from tests.github import (
    CHECK_RUN_SNAPSHOT,
    COMMENT_SNAPSHOT,
    golden_outcome,
    removed_constant,
    renamed_parameter,
)
from tests.github import write_snapshot as write_github_snapshot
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
from tests.remediation import (
    GUIDE_PROMPT_SNAPSHOT,
    README_PROMPT_SNAPSHOT,
    guide_document,
    readme_document,
)
from tests.remediation import removed_constant as remediable_constant
from tests.remediation import renamed_parameter as remediable_parameter
from tests.remediation import write_snapshot as write_prompt_snapshot
from tests.snapshots_api import SNAPSHOTS, render_snapshot
from tests.verification import guide_findings, hazards_findings
from veritas.adapters.github.checks import CheckRunRenderer
from veritas.adapters.github.review import body_for
from veritas.analysis.code import SemanticDiffer
from veritas.analysis.remediation import PromptBuilder
from veritas.cli.options import AnalyzeOptions, Verbosity
from veritas.cli.render import renderer_for
from veritas.cli.render.json_report import JsonRenderer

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

    outcome = analyse()
    text_options = AnalyzeOptions(path=DEMO_REPOSITORY, verbosity=Verbosity.VERBOSE)
    write_snapshot(REPORT_TEXT_SNAPSHOT, renderer_for(text_options).render(outcome))
    write_snapshot(REPORT_JSON_SNAPSHOT, JsonRenderer().render(outcome))

    write_github_snapshot(COMMENT_SNAPSHOT, body_for(renamed_parameter()))
    check_run = CheckRunRenderer().completed(
        golden_outcome(), "b" * 40, uncommented=(removed_constant(),)
    )
    write_github_snapshot(
        CHECK_RUN_SNAPSHOT,
        f"{check_run.title}\n\n{check_run.summary}\n\n{check_run.text}\n",
    )

    builder = PromptBuilder()
    write_prompt_snapshot(
        GUIDE_PROMPT_SNAPSHOT,
        builder.build(remediable_parameter(), guide_document()).render(),
    )
    write_prompt_snapshot(
        README_PROMPT_SNAPSHOT,
        builder.build(remediable_constant(), readme_document()).render(),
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
    sys.stdout.write(
        f"wrote {REPORT_TEXT_SNAPSHOT} and {REPORT_JSON_SNAPSHOT} "
        f"({len(outcome.report)} findings, {len(outcome.diagnostics)} diagnostics)\n"
    )
    for name in sorted(SNAPSHOTS):
        write_api_snapshot(name, render_snapshot(name))

    sys.stdout.write(f"wrote {COMMENT_SNAPSHOT} and {CHECK_RUN_SNAPSHOT}\n")
    sys.stdout.write(f"wrote {GUIDE_PROMPT_SNAPSHOT} and {README_PROMPT_SNAPSHOT}\n")
    sys.stdout.write(f"wrote {len(SNAPSHOTS)} dashboard responses under tests/fixtures/api/\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
