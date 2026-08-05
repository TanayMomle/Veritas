# ADR 0008 — The forge is an outer adapter that calls the pipeline and renders its findings

- **Status:** Accepted
- **Date:** 2026-08-05
- **Related:** [0001](0001-deterministic-verification.md), [0002](0002-hexagonal-architecture.md), [0003](0003-optional-embeddings.md), [0006](0006-verification-evidence-and-abstention.md), [0007](0007-cli-report-surface.md)

## Context

Phase 5 puts Veritas on a pull request. Four questions had to be answered before
any of it could be written, and three of them were deferred here by earlier
phases.

**The pipeline cannot compare two revisions.** `AnalysisPipeline.run` takes one
revision and builds an `AnalysisContext` with no `changes` and no
`base_symbols`. `AnalysisTarget.base_revision` and `AnalysisContext.changes` have
existed since phase 0 and nothing populates them. The progress register called
this debt item 17 and assigned it to **this phase**: *"it belongs beside the forge
adapter, not bolted onto the file walker."* Without it, `V006` and `V008` prove
nothing on a pull request and the `because:` line — the field that names the
author's actual edit, and the one the README leads with — is unreachable.

There are exactly two ways to get it. Modify the pipeline, or re-implement
index → diff → verify inside the adapter. The second is what ADR 0007 rejected by
name: *"the API and the GitHub adapter would each re-derive it, and the domain
model's claim that no consumer re-derives anything would quietly become false."*

**`ReportPublisher` cannot carry what a check run needs.** The port is
`publish(report: AnalysisReport) -> None`, and a report carries no diagnostics —
ADR 0007's recorded cost, debt item 1. A check-run summary that omits *"three
files failed to parse"* reports a clean bill of health over a repository that was
never read, which is the exact silence this project exists to stop.

**A base revision has its own diagnostics, and neither answer is right.** A file
that failed to parse at base does not reduce coverage of the *answer* — every
verdict rests on the head table — so reporting it beside the head diagnostics
sends a reader to a file that is fine now. Discarding it hides that the diff is
incomplete, and an incomplete diff is a missing `because:` line or, for `V006`, a
missing finding.

**A repository has to be obtained from somewhere.** Cloning, fetching and
authenticating are the parts of a forge integration that cannot be tested
offline, and they are also the parts with credentials in them.

## Decision

**1. `AnalysisPipeline.run` gains an optional `base_revision`.** Two additive
keyword fields: `base_revision: str | None = None` on `run`, and a
`differ: SemanticDiffer` on the object. With `base_revision=None` the code path
is byte-identical to phase 4 — proven by regenerating every snapshot in the
repository and getting no diff. With one, both revisions are indexed, the diff
reaches the context, and `AnalysisTarget.base_revision` is set.

Sequencing stays in the engine, which is where ADR 0007 put it. The alternative
put a second pipeline in an adapter.

**2. The GitHub publisher takes an `AnalysisOutcome`, and does not implement
`ReportPublisher`.** The frozen phase 0 port is left exactly as it is, and debt
item 1 gains its second caller — which ADR 0007 named as the condition that would
make widening the port cheap to argue. Widening it now would change a frozen
model for one publisher.

**3. One `BASE_REVISION_DEGRADED` diagnostic per run, and the base pass's own
diagnostics are dropped.** It carries the count and names the revision, not a
file. It says what the base failures are evidence *of* — that the comparison saw
less than the whole base revision, and a change may therefore be missing from a
finding's explanation — without pointing anyone at a path that parses.

**4. The adapter reads a checkout; it never produces one.** `GitSourceProvider`
satisfies `SourceProvider` over a git repository already on disk, put there by a
CI checkout step or by the worker hosting the App. Veritas holds no clone
credentials and opens no network connection for source, which is what lets the
whole pull-request workflow run against a repository built in a temporary
directory.

Git is invoked as a subprocess rather than through a library: `pygit2` needs
libgit2 wheels and `dulwich` is a runtime dependency the core deliberately does
not have ([ADR 0003](0003-optional-embeddings.md)), while git is present wherever
a checkout is. Only plumbing commands are used — `ls-tree`, `diff`, `cat-file` —
because porcelain output is shaped by a repository's own configuration.

**The number of git processes is constant in the size of the repository.** Six
for a pull-request analysis: one `rev-parse`, three `ls-tree` (head and base for
the symbol tables, head again for the documents), one `diff`, and a single
long-lived `cat-file --batch` through which every blob at both revisions is
streamed. Reading a file per `git show` would instead be one process per file,
and on a base-and-head pass over a real repository process creation dominates the
run.

**The comment surface is bounded per line, not per file.** A forge accepts an
inline comment only inside a hunk and rejects the *entire review* over one that
is not, so `GitSourceProvider.changed_lines` parses `git diff --unified=0` into
`{path: head lines}` and a finding is commented on only where some line of its
claim is inside a hunk. File-level bounding reads as sufficient and is not: a
stale sentence on line 5 of a guide whose line 100 was edited is in a changed
file and not a changed hunk. `changed_lines` is deliberately **not** added to
`SourceProvider` — the port is three read-only methods, and answering this needs
a diff *format* rather than a diff.

**5. Every comment is four fields read off a `Finding`, and nothing else.**
Claim, evidence, reason, verdict. The reason is the `because:` line, taken from
the `SemanticChange` the diff recorded. There is no branch in which Veritas
writes a sentence of its own about somebody's code. `tests/test_architecture.py`
asserts that no module under `veritas.adapters.github` imports the verification
or code-intelligence engines, and that the workflow reaches the engine through
`AnalysisPipeline.run` rather than calling a stage.

**6. Only comments carrying a fingerprint marker are ever created, updated or
suppressed.** Every comment body ends with `<!-- veritas:fingerprint:… -->`.
Authorship is decided by that marker and by nothing else — not the author login,
which changes with the token. A comment without one was written by a person and
is invisible to every code path in the publisher. A finding already present with
the same text is left alone rather than re-posted; one whose explanation changed
is edited in place.

**7. The check-run conclusion is `report.broken`, and nothing else.** Identical
to the exit-code policy in `veritas.cli.exits`, and pinned by a test that runs
both side by side over the same reports. No severity gate, and `LIKELY_STALE`
never blocks — ADR 0001's asymmetry, on a second surface. A review is always
posted as `COMMENT`, never `REQUEST_CHANGES`: the check run is the gate, and a
bot demanding changes is a bot that gets muted.

**A failed analysis completes the check run as `cancelled`, never `failure`.**
"I could not read the repository" and "your documentation is wrong" have
different owners and different fixes, which is the same distinction the exit
codes make.

**8. No HTTP server, and no new dependency.** The webhook receiver takes headers
and raw bytes and returns a typed decision; mapping that to a status code belongs
to whatever serves the endpoint, which this phase deliberately does not choose.
The signature is HMAC-SHA256 over the **raw body** — re-serialising and hashing
that would compare Veritas' JSON encoder against GitHub's, which agree until a
payload contains a non-ASCII repository name. The transport is a `Protocol` with
one `urllib` implementation behind an injectable seam.

**App JWT minting is not in this phase.** Signing a JWT with an RSA key needs a
cryptography library and a network round trip no offline test can exercise.
`TokenProvider` is the seam; `StaticTokenProvider` is what a GitHub Actions job
or a single-tenant deployment already has.

## Consequences

**Good**

- `because:` is reachable. A renamed parameter produces a comment naming
  `parameter_renamed` — the README's headline example, end to end, for the first
  time.
- The whole workflow is exercised offline: a real git repository in a temporary
  directory, the real pipeline, the real renderers, and a recording double where
  GitHub would be. No network, no token, no rate limit.
- Full-scan and incremental runs still share one code path, and the CLI's two
  snapshots did not move by a byte.
- Rendering is pure functions from an outcome to request objects, so what would
  be sent is pinned by snapshots and cannot be altered on the way past.

**Bad, and accepted**

- **Most findings will not be inline comments.** A comment must land inside a
  hunk. Veritas' central case is *code changed, documentation elsewhere became
  stale* — and that documentation is, by definition, outside the diff. Those
  findings go to the check-run summary in full. Nothing is dropped, but the thing
  a reviewer actually reads is a comment, and the common case does not get one.
- **A hand-written diff parser now exists.** `changed_lines` reads two line
  shapes out of `git diff --unified=0`. It is small and everything it fails to
  recognise costs a comment rather than inventing one, but it is a parser for a
  format nobody promised will not change.
- **Both revisions are indexed in full.** A three-file pull request on a monorepo
  indexes everything twice. Bounding indexing by `changed_paths` would produce
  *wrong verdicts* — a claim about an untouched file still needs its symbol — so
  the bound is on the review surface, not on the analysis. Per debt item 7,
  measure before optimising.
- **A second renderer exists.** `veritas.adapters` may not import `veritas.cli`,
  so the Markdown renderer is separate from `render/text.py`. It duplicates a
  *layout*, never a decision: no verdict, severity, count, ordering or
  fingerprint is recomputed, and a test asserts it.
- **The conclusion policy is written twice.** Same reason, same mitigation: both
  read `report.broken` and nothing else, and a test runs them side by side.
- **Veritas cannot obtain a repository.** Somebody else must produce the checkout.
  That is right for a CI job and insufficient for a hosted App, which will need a
  fetch strategy and the credentials to go with it.
- **The App cannot authenticate as an App.** Static credentials only.

## Alternatives considered

**Re-implement the stages in the adapter.** Rejected by ADR 0007 before this
phase existed, and the architecture test now enforces the rejection.

**Widen `ReportPublisher` to take an outcome.** Rejected for blast radius: a
frozen phase 0 port changes so one publisher can read one field. Cheaper to argue
later, with two callers.

**Merge the base revision's diagnostics into the outcome.** Rejected: it points a
reader at a file that parses perfectly at head, which is a false alarm in the one
record that exists to be trustworthy.

**Read the repository through the Contents API.** Rejected: one HTTP call per
file per revision is four thousand calls on a two-thousand-file repository. A
tarball per revision is one call but adds extraction, a traversal risk, and a
full transfer for a three-file diff.

**`git show` per file.** Rejected on process cost: thousands of spawns per
analysis, and process creation would dominate the run.

**Post findings outside the diff as top-level issue comments.** Rejected for now:
it is a second comment surface with a second idempotency problem, and the check
run already carries them where a reviewer can see them.

**Decide authorship by the author login.** Rejected: an App's token and a user's
token can both post under an account, and the login changes when the credential
does. The marker is in the body and survives both.

**Bound the analysis by `changed_paths`.** Rejected: it is the one optimisation
here that changes answers. A documented symbol in an untouched file must still be
in the symbol table, or the claim about it becomes a false break.

## Related

- Enforcement: `src/veritas/adapters/github/`, `src/veritas/adapters/git/`,
  `tests/test_architecture.py::test_the_github_adapter_never_derives_a_finding`,
  `tests/test_architecture.py::test_the_github_workflow_runs_the_pipeline_rather_than_the_stages`
- Snapshots: `tests/fixtures/github/comment.md`,
  `tests/fixtures/github/check_run.md`
- Narrative: [GitHub workflow](../architecture/github-workflow.md)
