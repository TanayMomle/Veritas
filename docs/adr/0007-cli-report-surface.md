# ADR 0007 — Diagnostics travel beside the report, and the exit code is a verdict

- **Status:** Accepted
- **Date:** 2026-08-05
- **Related:** [0001](0001-deterministic-verification.md), [0002](0002-hexagonal-architecture.md), [0003](0003-optional-embeddings.md), [0006](0006-verification-evidence-and-abstention.md)

## Context

Phase 4 gives the engine its first reader. Three questions had to be answered
before any of it could be written, and all three had been deferred to the phase
that owned a surface.

**Nothing carries a diagnostic to a reader.** `SymbolIndexer` and
`DocumentCollector` both produce `Diagnostic`s, and `AnalysisReport` — documented
as the single result type the CLI renders, the API serialises and the GitHub
adapter publishes — has no field for one. The progress register called this debt
item 1 and assigned the fix to this phase: *"adding the field is a change to a
frozen phase 0 model and needs its own decision, taken when the pipeline that
assembles a report exists."*

The obvious fix does not compile. `Diagnostic` lives in `veritas.analysis` and
`AnalysisReport` in `veritas.core`, and the dependency rule forbids the import
that would connect them. Adding the field means **moving `Diagnostic` into the
core**, which rewrites imports across three frozen phases and their tests, to
serve one caller.

**Nothing decides what a reader sees.** The engine emits a finding per claim, and
on real documentation `UNVERIFIABLE` outnumbers everything else — debt item 16,
also assigned here: *"the counters and the partition are there; choosing the
default belongs with the surface that has a reader."*

**Nothing turns a verdict into an exit status.** A checker is only useful in
continuous integration if a script can branch on the result, and the branch must
distinguish "the documentation is wrong" from "the tool could not run" — the two
have different owners and different fixes.

## Decision

**1. The pipeline returns an `AnalysisOutcome`, not a report.** `AnalysisOutcome`
holds the `AnalysisReport` and the diagnostics from every stage, deduplicated and
ordered. The frozen model is untouched, the dependency rule is intact, and
nothing is dropped. Consumers that must not lose coverage gaps take the outcome;
`ReportStore.save` still takes a report, and whether persistence needs the
diagnostics is a question for the phase that implements a store.

**2. The counters describe the code pass.** Both stages read every `.py` file —
once for symbols, once for docstrings — so summing their file counters would
report a repository at twice its size. `files_scanned`, `files_skipped`,
`parse_failures` and `symbols_indexed` come from indexing; `documents_scanned`
and `claims_extracted` from extraction. Nothing is hidden by the choice: a
document that could not be read is a diagnostic, and the diagnostics are carried
whole.

**3. Abstentions are counted by default and listed on request.** The default view
shows the findings that ask a human to change something, and the exact number of
every verdict beside them. `--verbose` prints every finding. The count is never
suppressed, at any verbosity, because it is the denominator that makes "no
findings" mean something ([ADR 0006](0006-verification-evidence-and-abstention.md) §2).
JSON is never filtered at all — a machine consumer selects for itself, and one
that was never sent the abstentions cannot know they existed.

`--quiet` prints findings and nothing else, which on a repository half of which
failed to parse would print nothing at all — and silence is the failure mode this
project exists to stop. So the count of diagnostics is written to standard error
even under `--quiet`. Standard output keeps its contract; the warning goes where
warnings go.

**4. The exit code is read off the verdict, and the threshold has two settings.**
`0` and `1` mean Veritas answered; every other code means it did not, so
`veritas analyze .` gates a build correctly without a script understanding any
code beyond zero. `--fail-on broken` is the default and `--fail-on none` reports
without gating.

There is deliberately no `--fail-on stale` and no severity threshold.
`LIKELY_STALE` is documented as a verdict that never blocks, and a severity gate
would let policy suppress a contradiction the symbol table proved — which is the
asymmetry [ADR 0001](0001-deterministic-verification.md) exists to protect.

| Code | Meaning |
| --- | --- |
| 0 | Analysed; nothing reached the threshold |
| 1 | Analysed; documentation is broken |
| 2 | Usage error (argparse's own) |
| 3 | Configuration error, including a missing install extra |
| 4 | The target could not be read, or the output could not be written |
| 70 | Internal error — `EX_SOFTWARE`, and the only code that means *file a bug* |
| 130 | Interrupted (128 + `SIGINT`) |

**5. The CLI is `argparse`, and the layer stays dependency-free.** A framework
would be the first runtime dependency Veritas has, against
[ADR 0003](0003-optional-embeddings.md), for a surface of one command and six
options. `tests/test_architecture.py` enforces it: a third-party import anywhere
under `veritas.cli` fails the build.

**6. The working tree is one revision.** `LocalSourceProvider` answers to the
token `WORKTREE` and refuses `changed_paths`. Reconstructing a base revision
means a version-control adapter, and a full scan is a mode ADR 0006 provides for
rather than a degraded one — at the documented cost that `V006` and `V008` prove
nothing without a diff.

## Consequences

**Good**

- The engine's first reader exists, offline, against a local checkout, with no
  network and no database — the property ADR 0002 built the CLI first to prove.
- Renderers are pure functions from an outcome to a string, so both are pinned by
  snapshots and neither can alter a finding on the way past.
- Every field in the JSON document is one model attribute. There is no second
  implementation of a verdict, a severity, a count or a fingerprint.
- `--output` writes exactly what standard output would have received, and
  progress and logs share standard error, so `--format json | jq` is safe.

**Bad, and accepted**

- **Diagnostics are outside the report.** Every future consumer must take the
  outcome, and one that takes only the report gets a silent coverage gap — the
  exact failure `Diagnostic` exists to prevent. The type system does not stop it;
  only this record and the pipeline's docstring do.
- **A skipped Markdown file is a diagnostic with no counter.** The file counters
  describe the code pass, so a document that was too large to read is visible
  only in the diagnostics section.
- **`because:` is unreachable from the CLI.** A full scan attaches no
  `SemanticChange`, so the line that names the author's actual edit — the one the
  README leads with — is rendered by the engine and pinned by a unit test, but
  cannot appear in a CLI run until an adapter can supply a base revision.
- **No colour, and no configuration file.** Output is identical piped or not, and
  every setting is still an environment variable. Both are choices to add less
  now; neither is free to reverse once scripts depend on the format.

## Alternatives considered

**Move `Diagnostic` into `veritas.core` and add the field.** Rejected for its
blast radius: three frozen phases and their tests change so one caller can read
one field. The move may still be right when a second consumer needs diagnostics
persisted, and it will be cheaper to argue then, with two callers instead of
none.

**Put the stage orchestration in the CLI.** Rejected: the API and the GitHub
adapter would each re-derive it, and the domain model's claim that no consumer
re-derives anything would quietly become false. Composition is the CLI's job;
sequencing is the engine's.

**Filter `UNVERIFIABLE` out of the JSON too.** Rejected: it is the coverage
record. A consumer can drop what it does not want; it cannot recover what it was
never sent.

**A severity threshold for `--fail-on`.** Rejected: severity is policy and the
verdict is fact. Fusing them lets a repository turn a proven contradiction into a
warning by editing one map, which is precisely how a checker stops being trusted.

## Related

- Enforcement: `src/veritas/cli/`, `src/veritas/analysis/pipeline.py`,
  `tests/test_architecture.py::test_the_cli_depends_on_nothing_but_the_standard_library`
- Snapshots: `tests/fixtures/cli/report.txt`, `tests/fixtures/cli/report.json`
- Narrative: [architecture overview](../architecture/overview.md)
