# Progress

Where Veritas is, and what it owes. Phases land in order; each is reviewed
before the next begins.

## Phases

| Phase | Scope | Status | Landed |
| --- | --- | --- | --- |
| 0 | Domain contracts, shared kernel, tooling | ✅ Complete | `e78e472` |
| 1 | Code intelligence — symbol table, semantic diff | ✅ Complete | `752b6db` |
| 2 | Claim extraction — Markdown and docstrings | ✅ Complete | `706c200` |
| 3 | Verification rule engine | ✅ Complete | `035a5ac` |
| 4 | CLI and reporting | ✅ Complete | `499a39e` |
| 5 | Developer workflow — git, webhooks, check runs, review comments | ✅ Complete | `1c81dea` |
| 6 | Analysis explorer — persistence, REST API, dashboard | ✅ Complete | `a65a7f1` |
| 7 | Deterministic AI assistance — prompts, providers, drafted patches | ✅ Complete | `d671628` |
| 8 | Release engineering — packaging, benchmarks, production documentation | ✅ Complete | `b309fd6` |

A completed phase is **frozen**: it changes only for a critical engineering
flaw, and the change is argued before it is made.

### Phase 1 — what landed

A Python repository becomes a deterministic `SymbolTable`; two revisions become
a typed `ChangeSet`. Tree-sitter lives behind `veritas.adapters.parsing`; the
engine in `veritas.analysis.code` never imports it. Anything that reduced
coverage — a skipped file, a parse failure, a qualified name claimed twice —
comes back as a `Diagnostic` rather than being dropped.

Two golden snapshots under `tests/fixtures/symbols/` pin the whole of extraction
and the whole of comparison, so a change to either fails a diff rather than a
review.

Details: [code intelligence](architecture/code-intelligence.md) ·
[ADR 0004](adr/0004-conservative-symbol-extraction.md)

### Phase 2 — what landed

Documentation becomes a `ClaimSet`, and every claim carries a `ClaimProvenance`
naming the rule that produced it and the evidence it saw. Markdown is scanned by
a dependency-free block scanner in `veritas.analysis.docs`; documented Python is
parsed by the standard library's `ast`, never executed; docstrings are lifted out
by an adapter and paired to their symbol by exact span equality.

Nothing here decides truth. Constructs that were recognised and then declined —
an unparseable example, a route with no handler, a parameter table under no
heading — become diagnostics rather than guesses.

Two snapshots under `tests/fixtures/docs/` pin the layer. The second is the one
that matters: `near_misses.claims.json` is empty, and every construct in the
fixture behind it looks like a claim.

Details: [claim extraction](architecture/claim-extraction.md) ·
[ADR 0005](adr/0005-deterministic-claim-extraction.md)

Phase 2 is **frozen**. Six gaps found during its review were examined, accepted
and deferred rather than fixed: route heading coverage, `Claim.identity` target
distinction, third-party symbol ownership, Markdown subset expansion, parser
agreement tests, and performance measurement. Each is written up in the register
below with what it costs while it is missing. None is an oversight, and none is
to be closed opportunistically inside another phase's work.

### Phase 3 — what landed

Claims meet the symbol table. Eight rules, dispatched by declaration rather than
by branch, each answering one claim kind and each abstaining where it cannot
cite the code. Every finding carries a claim, evidence, a reason and a verdict;
the verdict is read off an enumerated reason code, the message is rendered from a
template table, and the severity comes from one policy map — so no rule writes
its own prose, picks its own severity, or constructs a `Finding` at all.

**The head symbol table decides a verdict; a `SemanticChange` explains it.** That
is what makes the engine work identically on a pull request and on a full scan,
where `Finding.changes` is legitimately empty. Existence is the deliberate
exception: absence has three innocent explanations, so `V006` reports a break
only when the diff records a removal or a rename.

Three guards carry most of the precision, and each gives up real findings:
receiver binding, literal-only value comparison, and ownership scoping. All three
close a gap an earlier phase wrote down rather than fixed.

Sixteen of the thirty-six reason codes are abstentions. `UNVERIFIABLE` is not a
failure — it is the denominator without which "no findings" means nothing.

Two snapshots under `tests/fixtures/verification/` pin the layer. The second is
the one that matters: `hazards.findings.json` holds twenty findings and **no
breaks**, over a fixture where every construct looks verifiable and is not.

Details: [verification](architecture/verification.md) ·
[ADR 0006](adr/0006-verification-evidence-and-abstention.md)

Phase 3 is **frozen**.

### Phase 4 — what landed

The engine has a reader. `veritas analyze <path>` indexes a directory, extracts
its documentation, verifies every claim and renders the result — offline, with no
database, no forge and no runtime dependency, which is the property
[ADR 0002](adr/0002-hexagonal-architecture.md) built the CLI first to prove.

Three new pieces, and only one of them contains any reasoning. `LocalSourceProvider`
satisfies `SourceProvider` from a working tree and refuses to invent a second
revision. `AnalysisPipeline` runs the stages in order and folds their output into
an `AnalysisOutcome`. Everything under `veritas.cli` is composition, rendering and
one decision — the exit code — read off `AnalysisReport.broken`.

**Diagnostics travel beside the report rather than inside it.** Debt item 1 asked
for a field on `AnalysisReport`; the dependency rule forbids it, because
`Diagnostic` is an analysis type and the report is a core one. Moving the type
into the core would rewrite three frozen phases for one caller, so the pipeline
returns both instead. Argued in [ADR 0007](adr/0007-cli-report-surface.md), with
the cost recorded below.

The scope also changed: **persistence and the HTTP API moved to phase 5**. Both
were bundled with the CLI in the original plan and neither has a consumer until a
forge adapter exists; a schema designed against nobody's requirements is worse
than no schema.

Two snapshots under `tests/fixtures/cli/` pin the surface — one per format, over a
fixture repository that breaks four claims, abstains on two, agrees with six and
fails to parse one file.

Details: [architecture overview](architecture/overview.md#entry-points) ·
[ADR 0007](adr/0007-cli-report-surface.md)

Phase 4 is **frozen**. Six pieces of work were named during its review and
deliberately not done: revision comparison (17), timeout enforcement (18),
configuration-file support and colourised output (19), pipeline wiring
consolidation (22), and serialisation consolidation (23). Each is in the register
below with what it costs while it is missing. None is to be closed
opportunistically inside another phase's work, and none of the performance items
is to be acted on without a measurement first.

### Phase 5 — what landed

Veritas runs on a pull request. A webhook is verified, two revisions are read
from a checkout, `AnalysisPipeline` is **called**, and its findings are published
as review comments and a check run. Nothing in `veritas.adapters.github` verifies,
extracts, compares text or computes a finding — enforced by two new architecture
tests rather than by convention.

**The engine gained one thing, and it is the reason the phase exists.**
`AnalysisPipeline.run` takes an optional `base_revision`; given one it indexes
both revisions and hands the `ChangeSet` to the context. `V006` and `V008` can
now reach a verdict, and every other finding can name the edit that caused it —
the `because:` line the README leads with, unreachable from any surface until
now. Given none, the full scan is byte-identical: every snapshot in the
repository regenerated without a diff.

`GitSourceProvider` is the version-control adapter debt item 17 was waiting for.
It reads a checkout and never produces one — no clone, no fetch, no credentials —
and the number of git processes it spends is **constant in the size of the
repository** (six), because one long-lived `cat-file --batch` replaces a process
per file.

Two properties carry the workflow's trust. Only comments carrying a
`<!-- veritas:fingerprint:… -->` marker are ever created, updated or suppressed,
so a human's comment is invisible to every code path that could change one. And
`Finding.fingerprint` excludes line numbers, so a second push comments once.

The scope also changed: **persistence and the HTTP API moved to phase 6.** They
were bundled here and neither has a consumer; the forge adapter turned out to
need no store, and a schema designed against nobody's requirements is still worse
than no schema.

Two snapshots under `tests/fixtures/github/` pin the surface — one comment, one
check run.

Details: [GitHub workflow](architecture/github-workflow.md) ·
[ADR 0008](adr/0008-github-workflow-integration.md)

Phase 5 is **frozen**. Eight items were named during its review and deliberately
not done: inline comments for findings outside the diff (25), App JWT minting
(26), repository acquisition (27), the duplicated conclusion policy and Markdown
renderer (28), indexing cost on a large pull request (29), the hand-written diff
parser (30), delivery atomicity (31), and configuration-driven workflow options
(32). Each is in the register below with what it costs while it is missing. None
is to be closed opportunistically inside another phase's work, and **neither
performance item is to be acted on without a measurement first**.

### Phase 6 — what landed

The engine has a third reader. Analyses are kept, a REST surface serves them as
stable DTOs, and a React application explores them — and none of it decides
anything. `veritas.api` cannot import the verification, code-intelligence or
claim-extraction engines, reaches the pipeline only through
`AnalysisPipeline.run`, and permits **exactly one module** to turn a domain model
into a response. All three are architecture tests, not conventions.

**Persistence is a new port, and it is not the one that already existed.**
`ReportStore` takes an `AnalysisReport`, and a report cannot carry a `Diagnostic`
without moving the type into the core and rewriting three frozen phases — the
move [ADR 0007](adr/0007-cli-report-surface.md) rejected. So `OutcomeStore` lives
in `veritas.analysis`, beside the `AnalysisOutcome` it takes, and a dashboard
built on it cannot show a clean bill of health over a repository nobody could
read. Debt item 1 is answered; `ReportStore` is superseded and left in place.

`SqliteOutcomeStore` is `sqlite3` and `json` from the standard library. No ORM
and no SQLAlchemy — which the `service` extra had declared before a store existed
— because one JSON document per run plus six indexing columns has nothing for an
object mapper to map. One consequence is load-bearing: **persistence needs no
install extra**, which is what makes `GET /capabilities` describe a deployment
rather than restate a constant.

**The composition root moved.** `build_pipeline` and `build_provider` are now in
`veritas.adapters.composition`; `veritas.cli.wiring` re-exports them unchanged.
Debt item 22 set the trigger at a third caller, and the dashboard is it. Every
snapshot in the repository regenerated byte for byte, which is the evidence that
it was a move rather than a change.

**The dashboard is capability-driven.** Six optional behaviours are reported with
the reason they are on or off — in both states — and the browser renders that
reason verbatim where a surface cannot work. It never writes an explanation of
its own: two accounts of one deployment would disagree the first time a setting
changed.

Three refusals are the design. Findings are scoped to **one analysis**, never
searched across history, because a finding that survives four pushes exists in
four analyses and the reader's next question would have no answer on the page.
No statistic is a score — every number links back to the findings it counts.
And `POST /analyses` names a repository beneath a configured root, never a path,
and is not offered at all without one.

Seven recorded responses under `tests/fixtures/api/` pin the wire format, taken
from the same analysis `tests/fixtures/cli/report.json` is; an integration test
compares the two, so a divergence between the dashboard and the command line
fails a build rather than a review. `decode(encode(outcome)) == outcome` holds
over the golden outcome — a stronger guarantee than either existing
serialisation has.

Details: [dashboard](architecture/dashboard.md) ·
[ADR 0009](adr/0009-dashboard-and-persistence.md)

Three defects were found during its review and fixed rather than recorded: the
application could not start without the `parsing` extra, so the capability that
would have named the missing extra was unreachable; `/statistics` reported the
size of its own trend window as the number of stored analyses; and a key
collision in `SqliteOutcomeStore.save` could delete an analysis stored under a
different identifier.

Phase 6 is **frozen**. Eight items were named during its review and deliberately
not done: revision comparison from the dashboard (33), request-level analysis
deduplication (34), in-Python finding queries (35), the hand-written TypeScript
contract (36), URL-addressable explorer state (37), search matching verdict names
(38), concurrent store validation (39), and the third serialisation shape
(23, widened). Each is in the register below with what it costs while it is
missing. None is to be closed opportunistically inside another phase's work, and
**neither performance item is to be acted on without a measurement first**.

### Phase 7 — what landed

A language model can now draft the repair, and it appears downstream of every
decision that matters. A `VERIFIED_BROKEN` finding becomes a deterministic prompt
built from its own citations, one provider answers, and four checks stand between
that answer and a patch. Nothing under `veritas.analysis.remediation` or
`veritas.adapters.llm` can import the verification, code-intelligence or
claim-extraction engines, and none of them constructs a `Finding`, an `Evidence`,
a `Reason`, a `Verdict` or a `Severity` — both are architecture tests, not
conventions.

**The engine gained nothing, and that is the point.** `AnalysisPipeline` does not
import remediation and a test enforces it. An analysis is deterministic, offline
and free; a model call is none of those, and folding it into the sequence every
surface runs would make all three conditional on a setting. `build_remediation`
returns a stage or `None`, and a caller runs it after `AnalysisPipeline.run` the
way `PullRequestPublisher` does. Every snapshot in the repository regenerated
byte for byte.

**The metadata travels beside the fix, not inside it.** `SuggestedFix` is a
frozen phase 0 model with four fields that three wire formats already serialise;
provider, model, prompt version, timestamp and token usage have nowhere to go in
it. So `Suggestion` carries the fix plus a `GenerationMetadata` — the pattern
[ADR 0007](adr/0007-cli-report-surface.md) used for diagnostics and
[ADR 0009](adr/0009-dashboard-and-persistence.md) used for the store.
`RemediationService` still implements `FixGenerator`, so a report can carry a fix
through every surface that already knows how to show one.

**No vendor SDK, and therefore no install extra.** All four providers — OpenAI,
Anthropic, Gemini, Ollama — are `urllib.request` and `json` behind the same
`Transport` seam `adapters/github/client.py` established, so each is exercised
against a recorded response with no key and no socket. The `llm` extra is emptied
and kept declared; `GET /capabilities` stops probing for `anthropic` and reports
the configured provider and model, which is now the only thing that decides the
answer.

**Two versions, because they move independently.** `PROMPT_VERSION` versions the
wording; `PROMPT_SCHEMA_VERSION` versions the payload's shape. Rewording a task
line breaks no parser, and adding a section can. Both are recorded on every
suggestion.

Three refusals are the design. The model never chooses **where** a patch applies:
the location and the original text are read off the finding, never out of the
answer. Only a **proven, bounded** break reaches a prompt — an `UNVERIFIABLE`
finding has nothing to repair towards. And **every failure degrades to no
suggestion**: a refusal, an unparseable answer, an outage, a replacement that
changed nothing, or one that tried to rewrite the page.

Two prompt snapshots under `tests/fixtures/remediation/` pin the layer — one
finding with a cause, one without — so a prompt is something a reviewer reads in
a diff rather than reconstructs from templates.

One phase 0 rule was **wrong and is narrowed**: `Settings.__post_init__` demanded
an API key whenever remediation was enabled, which was written when there was one
provider. A local Ollama authenticates with nothing, and a placeholder credential
invented to satisfy a validator is not a configuration. The rule is now "enabled,
and the provider requires a key".

Details: [remediation](architecture/remediation.md) ·
[ADR 0010](adr/0010-ai-assisted-remediation.md)

Phase 7 is **frozen**. Nine items were named during its review and deliberately
not done: the second stdlib HTTP transport (40), the absent production caller
(41), streaming (42), provider API drift (43), per-finding remediation budgets
(44), a provider self-test (45), provider benchmarking (46), prompt batching
(47), and suggestion persistence (48). Each is in the register below with what it
costs while it is missing. None is to be closed opportunistically inside another
phase's work, and **the benchmarking item is not a licence to optimise** — it
exists because there is no measurement.

### Phase 8 — what landed

Veritas is releasable, and **nothing it computes changed**. Every golden
snapshot in the repository regenerated byte for byte except one line — the
version string in `tests/fixtures/cli/report.txt` — which is the evidence that
this phase touched packaging and documentation rather than behaviour.

**One version is authoritative, and a test enforces it.** `veritas.__version__`
is read as text by hatchling (`dynamic = ["version"]`), restated by
`web/package.json`, and headed by `CHANGELOG.md`'s newest dated section;
`tests/test_release_metadata.py` fails the build on any disagreement, and
`tools.release check --tag` adds the git tag at release time. The failure this
repository was actually exposed to — bumping `pyproject.toml` and forgetting the
text report — is now impossible.

**Release tooling lives outside the product.** `tools/` is a top-level package
holding `tools.release` and `tools.benchmark`. It is in the sdist so a release
can be reproduced from it and **not** in the wheel; it imports Veritas and
Veritas never imports it, so `tests/test_architecture.py` did not gain a case
and no layer rule changed. A CI step asserts the wheel carries `py.typed` and no
`tools/` ([ADR 0011](adr/0011-release-engineering.md)).

**The first performance measurement exists, and it corrected the register
rather than confirming it.** A control workload — one revision read through
`git cat-file` — was added precisely so the comparison's cost could not be
attributed to whichever cause the reader already believed in. Against that
control — same commit, same provider, one difference — a two-revision comparison
costs **1.45×, not the 2× debt 29 assumed**, because the base pass indexes only:
it collects no documents, extracts no claims and verifies nothing. Cost is close
to linear in file count from 50 to 1000 modules. Nothing was optimised, which is
the point ([performance](performance.md)).

**A packaging defect now fails a pull request, not a tag.** The `package` job
builds both artefacts, installs the *wheel* into a clean environment, and makes
it analyse `examples/demo/` end to end — including asserting that a repository
with broken documentation still exits `1`. A release that cannot analyse a
repository is not a release.

**Debt 24 was misdiagnosed, and is now recorded correctly.** It described a
disagreement between two ruff versions. The truth is that the tree has never
been `ruff format`ed: 51 files disagree with *every* version at the configured
line length, and the older pinned ruff additionally fails the **lint** gate,
because `PLC0415` does not exist in it while the tree carries
`# noqa: PLC0415`. CI's format step had therefore never passed. Ruff is pinned
`>=0.16,<0.17`, the format gate is scoped to the paths phase 8 introduced, and
CI, pre-commit and `FORMATTED_PATHS` are asserted to agree by a test rather than
by three copies of a list.

Two things were deliberately **not** done. The golden corpus stays specified and
empty — filling it is phase 3's work, not a release task, and it is now recorded
as a limitation rather than an omission. And the 51 unformatted files stay
unformatted: reformatting frozen phases inside the release meant to prove
nothing changed is exactly the wrong commit to bury it in.

Details: [release process](release.md) · [performance](performance.md) ·
[limitations](limitations.md) · [compatibility](compatibility.md) ·
[deployment](deployment.md) · [security](security.md) ·
[ADR 0011](adr/0011-release-engineering.md)

Phase 8 is **frozen**. Five items were named during its review and deliberately
not done: the empty golden corpus (49), repository-wide formatting (24,
rewritten), the unexercised publish job (50), single-platform measurement (51),
and dashboard screenshots (52). Each is in the register below with what it costs
while it is missing.

## Technical debt

Known, deliberate, and deferred. Each entry names what is missing, what it costs
while it is missing, and the phase that should close it. Nothing here is a bug:
these are decisions to do less now, recorded so the next author inherits the
reasoning rather than rediscovering the gap.

**Nothing in this register is a licence to optimise on a hunch.** The
performance item exists because there is no measurement; the fix is to measure,
not to tune.

### 1. ~~`AnalysisReport` carries no diagnostics~~ — *closed in phase 6*

Answered by `AnalysisOutcome`, which carries the report and the diagnostics side
by side. The field this entry originally asked for cannot exist: `Diagnostic`
lives in `veritas.analysis` and `AnalysisReport` in `veritas.core`, and the
dependency rule forbids the import. Adding it means moving the type into the
core, which rewrites three frozen phases to serve one caller
([ADR 0007](adr/0007-cli-report-surface.md)).

*What remains:* nothing in the type system stops a future consumer from taking
the report alone and losing the record of what could not be checked.
`ReportStore.save` takes a report, so persisted reports will not carry
diagnostics. Revisit when a store exists and a second consumer needs them — the
move will be cheaper to argue with two callers than with none.

*Phase 5 supplied the second caller.* `PullRequestPublisher` takes an
`AnalysisOutcome` and deliberately does **not** implement `ReportPublisher`: a
check-run summary that omitted "three files failed to parse" would report a clean
bill of health over a repository nobody read.

*Phase 6 closed it, and not by editing the core.* `OutcomeStore`
(`veritas.analysis.storage`) takes an `AnalysisOutcome`, so a stored analysis
carries its diagnostics and the dashboard cannot report a clean bill of health
over a repository nobody could read. The port lives in the analysis layer because
that is where `AnalysisOutcome` does; moving `Diagnostic` into the core to reuse
`ReportStore` would still rewrite three frozen phases for one caller.
**`ReportStore` is superseded and left in place** — untouched, unimplemented, and
now documented as such ([ADR 0009](adr/0009-dashboard-and-persistence.md) §2).
Deleting it is a frozen phase 0 edit with no benefit beyond tidiness.

### 2. Grammar node vocabulary is duplicated — *a grammar bump, or a second language*

Tree-sitter's *API* is confined to `parsing/treesitter.py` and `parsing/nodes.py`,
but its *node-type strings* (`identifier`, `string`, `block`, …) are declared
privately in six modules under `parsing/python/`.

*Cost until then:* a grammar upgrade means auditing seven files instead of one,
and the module docstring's "confined to two modules" claim is true only of the
API. Phase 2 added a seventh (`python/docstrings.py`) rather than consolidating,
because the phase's own risk lay elsewhere. Consolidate into one vocabulary
module when a second language adapter or a grammar bump forces the issue.

### 3. ~~`self` and `cls` binding is undecided~~ — *closed in phase 3*

Answered in `veritas/analysis/verification/signatures.py`, in the verifier rather
than the parser, which keeps reporting what is written. Two views of one
declaration exist: name lookups use the **declared** signature so documentation
that mentions `self` still matches, and arity and ordering use the **bound** one.
The receiver is dropped only when the declaration is a method whose first
parameter is literally `self`/`cls` and the documentation does not name it too.

### 4. `__all__` does not affect publicity — *unscheduled*

`Symbol.is_public` follows the underscore convention and inherits down the scope
chain. A module that exports a deliberately narrow `__all__` is not respected,
and a re-export in a package `__init__.py` is not indexed under the name it is
re-exported as.

*Cost today:* documentation writing `mypkg.Client` for a symbol whose qualified
name is `mypkg.client.Client` resolves to nothing. Phase 3 made this a **false
negative rather than a false positive**: `V006` requires change evidence, so an
unresolvable reference abstains with `UNRESOLVED_IN_SCOPE` instead of being
reported as deleted. Closing it would raise recall, not precision, which is why
it is no longer on any phase's critical path.

### 5. CLI flags are neither extracted nor verified — *unscheduled*

`SymbolKind.CLI_FLAG` and `ClaimKind.CLI_FLAG` both exist and nothing produces
either. Finding `add_argument` and `click.option` calls means reading function
bodies, which the adapter deliberately does not walk.

*Cost today:* documented command-line flags cannot be verified at all. Phase 3
deliberately ships **no** `CLI_FLAG` rule rather than an unreachable one; such a
claim reaches `V000-unverifiable` with a `NO_RULE` reason naming the kind. The
work is one adapter change plus one rule, and it is a phase of its own.

### 6. `.pyi` stubs are not parsed — *unscheduled*

`PythonAdapter` claims `.py` only. `client.pyi` and `client.py` describe one
module, so indexing both would put two declarations of every symbol into a table
that must have one.

*Cost until then:* a typed library whose real signatures live in stubs is
verified against the implementation's signatures, which may be less precise.
Closing this needs a merge rule, not just an extension.

### 7. ~~No performance measurement~~ — *closed in phase 8*

The benchmark exists: `python -m tools.benchmark`, outside the product tree,
with five workloads, a documented method and results recorded against a named
machine ([performance](performance.md)). A full scan of this repository is
1.398 s over 327 files, cost is close to linear from 50 to 1000 modules, and
peak heap is 14.7 MiB.

**Nothing was optimised.** The allocation-heavy paths this entry named — source
UTF-8 encoded twice per file, body hashing decoding every leaf token
individually — are still there. They are now measured rather than suspected, and
the measurement does not make either urgent.

*What remains:* one machine, one operating system, and no workload above 1000
modules (51). `analysis_timeout_seconds` is still unenforced (18), which is now
a separate question from measurement rather than blocked on it.

### 8. ~~Claims can name things the repository never owned~~ — *closed in phase 3*

Answered by ownership scoping in `VerificationContext`: a repository owns a root
when it declares a module under it, and an unresolved reference is classified
`UNRESOLVED_IN_SCOPE` or `UNRESOLVED_UNOWNED`. Both abstain — the distinction is
a diagnostic, never a verdict — so a third-party call and a doctest receiver
nobody constructs are never reported as deleted symbols. Pinned by
`hazards.findings.json`, which contains no break.

### 9. Routes documented without a handler are not claimed — *unscheduled*

`Claim.subject` is validated as a dotted symbol reference, and `POST /v1/users`
is not one. Where documentation does not name the handler beside the endpoint,
the route is recorded as a `CLAIM_SUBJECT_UNKNOWN` diagnostic instead of a
claim. Most real documentation does not name the handler.

*Cost until then:* route coverage is close to nominal, and `SymbolKind.ROUTE` is
extracted by phase 1 with nothing to verify against it. Closing this means
either relaxing `Claim` subject validation for `ROUTE` — a change to a frozen
phase 0 model, needing its own decision — or accepting the gap permanently.

A smaller related gap: routes are recognised in code spans and table cells only.
`### POST /v1/users` written as a bare heading is missed **without** a
diagnostic, because the heading is consumed as a subject candidate before any
route rule sees it. That one is a straight bug in rule placement rather than a
model limitation, and it is cheap to close.

### 10. Claim identity does not distinguish `target` — *phase 0, if ever*

`Claim.identity` is `(path, kind, subject, normalised text)`. Two parameters
documented on one physical line — NumPy's `rows, scale : int` — produce two
claims with identical identities, and the deduplication in
`ExtractionResult.build` keeps the first. Keyword arguments avoid this only
because each claim quotes its own `name=value` fragment.

*Cost until then:* one documented parameter per multi-name declaration is
silently lost. It is a false negative, not a wrong claim, which is why it was
left rather than worked around with reconstructed text.

### 11. The Markdown scanner is a subset — *unscheduled*

Indented code blocks, setext headings, HTML blocks and code spans wrapped across
a line break are not recognised. Reference-style links and footnotes are read as
ordinary prose.

*Cost until then:* claims inside those constructs are missed. The risk that
matters is not the missing claim but a misclassification moving a span, which is
why the scanner is pinned by unit tests on each construct rather than only by
the golden snapshot.

### 12. Two Python parsers now exist — *unscheduled*

Tree-sitter reads repository source; `ast` reads documented snippets. The split
is deliberate ([ADR 0005](adr/0005-deterministic-claim-extraction.md)) and they
never parse the same text, but they must agree about one thing: what counts as a
docstring. That agreement is currently guaranteed by calling one shared function
(`bodies.docstring_nodes`), not by a test that would catch the two drifting.

*Cost until then:* nothing today. If a future change gives either parser its own
opinion about docstrings, documents would be extracted from text no symbol
admits to carrying, and the pairing would fail silently.

### 13. `V003` depends on `V002` receiving a claim — *unscheduled*

A default claim about a parameter the declaration does not have abstains with
`PARAMETER_ABSENT_DEFERRED` rather than reporting, because every construct that
produces a default claim — a docstring field, a table row with a `Default`
column — produces a parameter claim on the same line, and reporting both would
put two comments on one line about one mistake.

*Cost today:* nothing, and the dependency is on extraction behaviour rather than
on a contract. If a future extractor emits a default claim with no parameter
claim beside it, that default becomes a silent false negative. Closing it means
either an extraction invariant expressed in a test, or a rule that can see the
other claims about its subject — and the second is a widening of what a rule may
consult, which needs its own decision.

### 14. A signature claim reports one contradiction — *unscheduled*

A documented call is several assertions. When more than one disagrees, the first
in a fixed order is the finding and the rest are not reported until it is fixed.

*Cost today:* a reviewer fixing a renamed keyword may find a second finding on
the same line on the next push. The alternative — several findings for one claim
— is the noise ADR 0005 §5 exists to prevent, so this is the lesser of two costs
rather than an oversight.

### 15. Route matching is exact string equality — *unscheduled*

`V007` compares `METHOD /path` as text, which is safe because phase 1 and phase 2
write it identically. It means `GET /v1/widgets/` does not match
`GET /v1/widgets`, and `/{id}` does not match `/<id>` or `/:id`.

*Cost today:* a documented route whose path is spelled differently from the
decorator is reported as **broken** where the handler declares other routes. That
is the one place in phase 3 where a formatting difference can reach a verdict,
and it is the first thing to revisit if a false positive is ever reported against
this rule.

### 16. ~~`UNVERIFIABLE` has no presentation filter~~ — *closed in phase 4*

Closed in `veritas.cli.render.text`, in the surface that has a reader rather than
in the engine. The default view lists the findings that ask a human to act and
prints the exact count of every verdict beside them; `--verbose` lists all of
them; `--quiet` lists only findings. The counts are never suppressed at any
verbosity, and the JSON document is never filtered at all.

### 17. The CLI cannot compare two revisions — *partly closed in phase 5*

The version-control adapter now exists. `GitSourceProvider` reads any revision a
repository holds and answers `changed_paths`, `AnalysisPipeline.run` takes a
`base_revision`, and the GitHub workflow uses both — so `V006`, `V008` and the
`because:` line are reachable on a pull request.

*What remains:* **the CLI still cannot.** `veritas analyze` builds a
`LocalSourceProvider` and passes no base, so every command-line run is still a
full scan and the headline output in the README is still produced by the engine
rather than by the command. Closing it is now small — a `--base` option, and
`build_provider` choosing `GitSourceProvider` when the path is a repository — but
it is a change to a frozen phase 4 surface with its own decisions in it: what
`--base` means when the working tree is dirty, and whether a directory that is
not a git repository should fail or fall back. Deliberately left for the phase
that owns the CLI again.

### 18. `analysis_timeout_seconds` is still unenforced — *unscheduled*

The CLI reads `max_file_bytes` and ignores the timeout, exactly as every other
caller does. Enforcing a wall-clock bound in-process needs threads or signals, and
neither belongs in a phase that has no measurement to justify a budget (debt 7).

*Cost until then:* the only bound on a pathological repository is still the file
ceiling, and a user's only recourse is `Ctrl-C` — which exits 130 cleanly, and is
the reason that code exists.

### 19. Renderers have no colour and the CLI has no configuration file — *unscheduled*

Output is identical piped or not, and every setting is an environment variable.
Both were choices to add less: colour is a second rendering axis that would make
the snapshot tests weaker, and a config file is a second source of truth beside
`VERITAS_*`.

*Cost until then:* a long report is harder to scan than it could be, and a team
that wants shared settings commits an environment file rather than a
`veritas.toml`. Neither is free to reverse once scripts depend on the format,
which is the argument for deciding late rather than early.

### 20. The repository is named after a directory — *partly closed in phase 5*

`GitSourceProvider` takes an `identifier`, and the GitHub workflow passes
`owner/name` from the webhook payload, so a report produced on a pull request is
attributed correctly.

*What remains:* the CLI still has no `--repository` flag, so `veritas analyze .`
inside a checkout called `work` still produces a report identified as `work`. It
is one option and one line, and it belongs with debt 17 in the phase that reopens
the CLI.

### 21. `--include` matches a string prefix, not a path prefix — *unscheduled*

`--include src` also matches `srcgen/`, because both this provider and the
in-memory fake implement the port's `prefixes` argument as `str.startswith`.

*Cost today:* an over-broad selection is analysed, never a wrong verdict — every
finding still cites the file it came from. Fixing it means changing the port's
contract for every implementation at once, which is a phase 0 decision rather
than a CLI one.

### 22. ~~Two wirings of the same pipeline exist~~ — *partly closed in phase 6*

The trigger this entry named — a third caller — arrived, and the composition root
moved to `veritas.adapters.composition`, which is the lowest layer both entry
points may import. `veritas.cli.wiring` is now a re-export with an identical
`__all__`, and every snapshot regenerated byte for byte.

*What remains:* `tests/verification.py::build_context` still composes its own set
for the rule tests, so a new extractor still reaches only the wiring that names
it. Routing the test helpers through the shared root is the rest of the work, and
it touches frozen phase 3 helpers for no behaviour change.

The original entry, for the record:

`veritas.cli.wiring` composes the adapters, extractors and rules for a real run;
`tests/verification.py::build_context` composes most of the same set to build an
`AnalysisContext` for the rule tests. They can drift: a rule added to
`DEFAULT_RULES` reaches both, but a new extractor reaches only the one that names
it.

*Cost until then:* a corpus test could pass against a wiring no user has. The
test helpers were not changed to route through `AnalysisPipeline` because they
predate it and belong to frozen phases; the honest fix is a single shared
composition root that both use, taken when a third caller makes it worth the
churn.

### 23. Three serialisation shapes exist — *widened in phase 6, unscheduled*

`tests/golden.py` serialises symbols, claims and findings for the snapshots;
`veritas.cli.render.json_report` serialises a whole outcome as the CLI's wire
format; and `veritas.adapters.storage.codec` serialises one for the store. They
describe overlapping objects in different shapes, and a reader will assume they
agree.

The third was unavoidable rather than convenient: `veritas.api` and
`veritas.adapters` may not import `veritas.cli`, which is the same layer rule
that produced the two renderers of debt 28.

*Cost until then:* less than it looks, and it is now measured rather than
asserted. `decode(encode(outcome)) == outcome` is pinned over the golden outcome,
so the storage shape provably loses nothing — including the columns the CLI
format drops — and a contract test asserts the API's finding shape carries every
scalar the CLI document does. Coupling them would make a phase 3 regression net
depend on a phase 4 format decision. Revisit if a fourth appears.

### 24. Formatting is adopted forward from phase 8 — *repository-wide adoption deferred*

`ruff format` runs over `tools/` and `tests/unit/tools/` — the paths phase 8
introduced — and not over the repository. Fifty-one files written across phases
1 to 7 disagree with the formatter at the configured line length.

This entry previously described a *version disagreement* between the pinned
pre-commit ruff and the development virtualenv's. That diagnosis was wrong, and
the correction is worth keeping:

- **No ruff version agrees with the tree.** The formatter was never run. At
  `line-length = 100` both 0.8 and 0.16 want to reformat the same 51 files; at
  88 they want 210.
- **The older pin fails the lint gate too.** `PLC0415` does not exist before
  ruff 0.16, so the `# noqa: PLC0415` directives in
  `adapters/parsing/treesitter.py` are reported as unused (`RUF100`).
  Downgrading turns one red gate into two.
- **CI's `ruff format --check .` step had therefore never passed**, which made
  the branch protection it belonged to unachievable rather than merely untidy.

Phase 8 pinned ruff `>=0.16,<0.17` — the version the tree lints clean under —
kept `ruff check` repository-wide, and scoped the format gate. `FORMATTED_PATHS`
in `tools/release.py` is the single list; `tests/unit/tools/test_release.py`
asserts `.github/workflows/ci.yml` and `.pre-commit-config.yaml` both read it.

*Cost until then:* two rules for one repository, which a contributor has to be
told about (`CONTRIBUTING.md` tells them), and a new top-level directory is
unformatted until somebody adds it to the list. Closing it means one
formatting-only commit touching 51 frozen files, which is a decision to approve
on its own terms — not something to fold into a release whose claim is that
nothing changed.

### 25. The common case gets a summary, not a comment — *unscheduled*

GitHub accepts an inline review comment only on a line inside a diff hunk, and
rejecting one rejects the whole review. Veritas exists for *code changed,
documentation elsewhere became stale* — and that documentation is, by definition,
outside the diff. So the product's central case reaches a reviewer as an entry in
the check-run summary, while the comment surface serves the narrower case where
the author edited the sentence and left something stale in it.

*Cost today:* nothing is dropped — `_partition` sends every such finding to the
check run and a test asserts it — but a summary is read less than a comment, and
a finding nobody reads is close to a finding nobody has. Closing it means a
second surface: a top-level issue comment carrying the findings outside the diff,
with its own idempotency problem and its own way of becoming noise. That is a
decision about how loud Veritas should be, and it deserves its own record rather
than being added because it is easy.

### 26. The App cannot authenticate as an App — *unscheduled*

`TokenProvider` is the seam and `StaticTokenProvider` is the only implementation.
A real GitHub App signs a JWT with an RSA private key and exchanges it for an
installation token, which needs a cryptography dependency and a network round
trip.

*Cost until then:* Veritas runs as whatever `GITHUB_TOKEN` or personal access
token it is given, so it cannot serve several installations and its comments are
attributed to a user rather than to an App. Every other part of the App shape —
webhook, check runs, installation id on the target — is present and waiting for
it. Deliberately absent rather than half-built: the exchange cannot be exercised
by any test that does not hit GitHub.

### 27. Veritas cannot obtain a repository — *unscheduled*

`GitSourceProvider` reads a checkout that already exists. Nothing clones,
fetches, or handles a revision the local repository has never seen.

*Cost until then:* correct and sufficient for a CI job, where the checkout step
already ran; insufficient for a hosted App, which must fetch before it can read
and needs the credentials to do so. That is where the network failure modes, the
disk budget and the cache-eviction policy all live, and none of them can be
designed against a deployment that does not exist yet.

### 28. Two conclusion policies and two renderers exist — *unscheduled*

`checks.conclusion_for` and `cli.commands.analyze._exit_code` are the same
policy written twice; `github.review` and `cli.render.text` render the same four
fields twice. The layer rule is why: `veritas.adapters` may not import
`veritas.cli`.

*Cost until then:* less than it looks, and it is measured rather than asserted.
Both policies read `AnalysisReport.broken` and nothing else, and
`test_it_agrees_with_the_exit_code_on_every_report` runs them side by side over
the same reports. The renderers duplicate a *layout*, never a decision — no
verdict, severity, count, ordering or fingerprint is recomputed, which an
architecture test enforces. The honest fix is a shared presentation module below
both, and it is not worth a new layer for two consumers. Revisit at three.

### 29. A pull request indexes the whole repository twice — *unscheduled*

Base and head are both indexed in full, whatever the diff touched. A three-file
pull request on a monorepo pays for every file, twice.

*Cost, now measured (phase 8):* **1.45×, not 2×.** Against a git-backed scan of
the same commit, adding a base revision costs +0.65 s on 1.44 s, and +8.9 MiB on
14.3 MiB. The base pass indexes only — no documents, no claims, no verification
— so it is cheaper than the head pass by more than half
([performance](performance.md)).

The obvious fix remains **wrong**: bounding the index by `changed_paths` changes
answers, because a claim about an untouched file still needs that file's symbol.
What is safe is narrower — skipping the base pass entirely when the diff
contains no file any language adapter claims — and the measurement says it is
worth even less than it looked. Nothing here justifies the work.

### 30. A hand-written diff parser exists — *unscheduled*

`GitSourceProvider.changed_lines` reads `+++ b/<path>` and `@@ -a,b +c,d @@` out
of `git diff --unified=0`. It exists because a review comment must land inside a
hunk and bounding by file alone gets the whole review rejected (debt 25's
neighbour, and the reason `changed_paths` is not enough).

*Cost until then:* it is a parser for a format git documents but does not
version. Every shape it fails to recognise contributes nothing, so a change to
the output costs comments rather than producing wrong ones — the same asymmetry
the rest of the system is built on. Closing it means either
`git diff --raw`-plus-per-file parsing (more processes) or a dependency, and
neither is worth it for two regular expressions.

### 31. Delivery is not atomic — *unscheduled*

`PullRequestPublisher.publish` posts comments and then creates the check run. A
failure between the two leaves comments on the pull request and no check.

*Cost today:* small and self-correcting. The next push re-runs the analysis, the
fingerprints match what is already there, nothing is duplicated, and a check run
is created. The ordering is deliberate — the check run is what a merge gate reads,
so it is written last, when everything it reports on has landed. A genuine fix
needs idempotency keys the API does not offer for reviews, so this is a limit to
know about rather than a bug to fix.

### 32. The workflow has no configuration — *unscheduled*

Three switches exist in code and nothing sets any of them.
`CheckRunRenderer.gating` decides whether a proven break fails the check and is
always `True`; `PullRequestWorkflow.prefixes` restricts the analysis and is
always empty; `HttpGitHubClient.api_root` points at GitHub Enterprise and is
always `api.github.com`. There is no `VERITAS_*` setting for any of them, and
nothing per-repository — no `veritas.toml`, no ignore list, no severity policy.

*Cost today:* `neutral` is a tested code path with no caller, which is worse than
either wiring it or deleting it. A repository that wants Veritas to report
without gating cannot ask for it, and a monorepo that wants one subtree analysed
cannot say so. Closing it is not a matter of adding settings: it reopens debt 19
(there is still no configuration file, deliberately) and it has to decide whether
policy lives in the environment, in the repository being analysed, or in the App
installation — three different trust models, because a setting read from the
analysed repository is a setting the author of a pull request can change.

### 33. The dashboard cannot ask for a comparison — *unscheduled*

`POST /analyses` builds a `LocalSourceProvider` and scans the working tree, so
every analysis the dashboard requests is a full scan. `V006` and `V008` abstain
and no finding carries a `because:` line. Stored analyses produced elsewhere — a
pull request — do carry one, and the field is present on every finding either
way.

*Cost today:* the dashboard's own analyses are strictly weaker than the ones a
pull request produces, and a reader has no way to ask for the stronger kind.
Closing it means choosing a provider by whether the target is a git repository
and deciding what a requested revision means when the working tree is dirty —
which is debt item 17's decision, deliberately left with the surface that owns
it. `GET /capabilities` reports `revision_comparison` as unavailable rather than
omitting it, so the limit is visible rather than inferred.

### 34. A requested analysis is never deduplicated — *unscheduled*

`OutcomeStore.save` takes an optional key and collapses two requests for one
target into one analysis. `AnalysisService` never supplies one, because what it
analyses is a working tree: two identical requests can legitimately see different
files, and returning the earlier answer for the later request would be returning
a result for files nobody looked at.

*Cost today:* two browser tabs asking for the same repository run the analysis
twice. The mechanism ships and is exercised by the store's conformance tests, so
the phase that closes debt 33 inherits a working deduplication rather than a
design task — a reproducible target is exactly the case the key is correct for.

### 35. Findings are filtered in Python, over one loaded analysis — *unscheduled*

`veritas.api.queries` searches, filters, sorts and pages a list the store already
decoded. The store's job stops at "return this analysis"; no predicate reaches
SQL.

*Cost until then:* one request decodes one whole analysis, so a repository whose
analysis holds tens of thousands of findings pays for all of them to show fifty.
Unmeasured, which is the point — this is debt 7's territory and the first step is
a benchmark. The design is shaped so the fix is contained: the port and the
SQLite adapter are the only things that would move, and `FindingQuery` is already
the shape a `WHERE` clause would be built from.

### 36. The TypeScript contract is hand-written — *unscheduled*

`web/src/api/types.ts` restates `veritas/api/schemas/` by hand. The two can
drift, and nothing fails when they do except a runtime `undefined`.

*Cost until then:* small and bounded — the recorded responses under
`tests/fixtures/api/` describe the same documents, so a shape change is visible
in a diff a reviewer reads. Generating the client from the OpenAPI document adds
a build step and a checked-in artefact to keep in sync, which is not worth it for
eight endpoints. Revisit when the surface grows or a second client exists.

### 37. The explorer's state is not in the URL — *unscheduled*

Search, filters, sort and page live in React state. `/analyses/{id}` is
shareable; *"the broken findings under `docs/` in this analysis"* is not, and a
reload loses the view.

*Cost today:* the thing a reader most wants to send a colleague is the one thing
they cannot link to, which for an inspection tool is the wrong way round. Closing
it is a `useSearchParams` change in one component plus a decision about which
defaults are omitted from the query string — small, and deliberately not taken
inside the phase that introduced the component.

### 38. Free-text search matches verdict and severity names — *unscheduled*

`veritas.api.queries._haystack` includes `finding.verdict.value` and
`finding.severity.value`, so typing `broken` returns every `verified_broken`
finding and `low` returns every low-severity one.

*Cost today:* a search that quietly behaves like a filter, next to filter chips
that already do it properly. It is defensible — the reader can see both strings
on the row — but it is a surprise, and the fix is deleting two lines. Left
because narrowing a search is a behaviour change and the filters make it
redundant rather than harmful.

### 39. Concurrent access to the store is asserted sequentially — *unscheduled*

`SqliteOutcomeStore` opens a connection per operation, sets WAL, and resolves a
deduplication-key collision with `ON CONFLICT … DO NOTHING` followed by a read of
whoever holds the key — so two writers cannot displace each other's analyses.
Every one of those properties is exercised by a **single-threaded** test.

*Cost until then:* the concurrency the design claims is argued rather than
demonstrated. It is the right claim — SQLite in WAL mode with one writer is what
[the architecture overview](architecture/overview.md) targets — but a second
`veritas-api` process over one file is trivially easy to start, and nothing in
the suite would notice if the busy timeout, the transaction boundary or the
conflict clause regressed. Closing it means a test that runs two writers and a
reader against one file and asserts no analysis is lost, which is a test with a
scheduler in it and needs care to keep deterministic.

### 40. Two standard-library HTTP transports exist — *unscheduled*

`adapters/github/client.py` and `adapters/llm/transport.py` both define
`Request`, `Response`, `Transport` and a `urllib` sender. They are the same forty
lines twice.

*Cost until then:* a fix to one — a proxy setting, a retry policy, a redirect
rule — reaches only its own callers. Consolidating means editing a frozen phase 5
module for no behaviour change, which is debt 28's argument applied to a
transport instead of a renderer. The LLM copy diverges in two ways that were
needed rather than preferred: the timeout is per request, and a failure raises
`IntegrationError` rather than `PublishError`. Revisit at a third HTTP adapter.

### 41. Remediation has no production caller — *the phase that reopens a surface*

`build_remediation` returns a working stage, and nothing calls it. The CLI does
not draft fixes, the pull-request workflow does not attach them, and the
dashboard reports the capability without ever showing one.

*Cost today:* the feature is complete, tested and unreachable, which is the
weakest state a subsystem can be in — it will rot without anybody noticing.
Phase 7's scope excluded all three surfaces deliberately, and each one has its
own decision attached rather than a wiring line: the CLI has to decide whether a
network call belongs in an offline command; the pull request has to decide
whether a patch is a suggested-change comment (which GitHub only accepts inside a
diff hunk — debt 25's problem again) or a line in the summary; the dashboard has
to decide whether a reader may spend money by clicking. Whichever surface goes
first inherits debt 44's budget and debt 48's storage decision with it.

### 42. Streaming is not in the provider port — *unscheduled*

`LlmProvider.complete` waits for a whole answer. Every adapter asks its provider
not to stream, and Ollama's request says so explicitly.

*Cost today:* nothing, and deliberately so — a partial response cannot be parsed
into a patch, and the only consumer waits for the whole answer before it can act.
The cost arrives with a caller that wants to show a patch appearing: a progress
indicator over remediation would need either a second port method or a callback
threaded through the service, and neither is worth adding for a surface that does
not exist ([debt 41](#41-remediation-has-no-production-caller--the-phase-that-reopens-a-surface)).

### 43. Provider APIs drift, and the build will not notice — *unscheduled*

Four request shapes and four response shapes are hand-written against four APIs
that change. `anthropic-version` and Gemini's `v1beta` are pinned, which is the
whole of the mitigation; OpenAI's and Ollama's shapes are not versioned at all.

*Cost until then:* a provider that renames the field holding the answer produces
an `IntegrationError` at runtime rather than a red build. The failure mode is at
least the right one — the adapters name themselves in the error and no wrong
patch is produced — but a recorded response is only evidence about the day it was
recorded. Closing it means a contract test against a live API, which needs
credentials no CI job here has, or vendor SDKs, which
[ADR 0010](adr/0010-ai-assisted-remediation.md) rejected on stronger grounds.

### 44. Remediation has no budget — *unscheduled*

`RemediationService` drafts one patch per call and counts tokens after the fact.
Nothing caps how many findings a run may draft for, how much it may spend, or how
often a provider may be called.

*Cost today:* none, because nothing calls it in a loop. The moment debt 41 is
closed, an analysis with two hundred broken findings becomes two hundred model
calls, and `VERITAS_LLM_MAX_OUTPUT_TOKENS` bounds each one rather than the run.
The right shape is probably a cap on findings per run plus an ordering — most
severe first, which `Finding.sort_key` already gives — and it belongs with the
caller that decides what a run is.

### 45. A provider cannot be checked before it is needed — *unscheduled*

Nothing verifies that the configured provider, model, key and base URL actually
work until the first finding is drafted for. `build_remediation` proves the
settings are coherent; it proves nothing about the far end.

*Cost until then:* a typo in `VERITAS_LLM_MODEL` or a revoked key is discovered
by a run that had a patch to write, and the failure arrives as an
`IntegrationError` in the middle of somebody's work rather than at deployment.
Closing it means a `complete` against a minimal prompt — which is a paid call
that a health check would repeat, so it belongs behind an explicit command
rather than a startup probe, and that command needs a surface (debt 41).

### 46. Provider behaviour is unmeasured — *unscheduled*

There is no benchmark of latency, cost or answer quality across the four
providers, and no corpus of broken findings with known-good patches to measure a
model against. `MAX_CLAIM_LINES`, `MAX_ADDED_LINES` and `MAX_COMMIT_SUBJECT` were
chosen by judgement.

*Cost until then:* the defaults — `anthropic`, `claude-sonnet-5`, 1024 output
tokens, 60 seconds — are reasonable rather than evidenced, and there is nothing
to tell a reader which provider is worth its bill on their documentation. **This
is debt 7's territory and the first step is a measurement, not a tuning pass.**
The prompt snapshots make the input side reproducible, which is the half a
benchmark would otherwise have to invent.

### 47. Every finding costs its own request — *unscheduled*

One finding, one prompt, one call. Providers that accept a batch of prompts in
one request are not used, and neither is any concurrency.

*Cost until then:* nothing, because nothing drafts in a loop yet. With debt 41
closed it is latency and per-request overhead multiplied by the number of broken
findings. Batching is not free to adopt: it changes what a failure means — one
rejected request loses every patch in it — and it interacts with debt 44's budget
and with the statelessness the port currently gets for free. Decide it with debt
44, and after debt 46 says whether it is worth anything.

### 48. A suggestion cannot be stored — *the phase that closes debt 41*

`OutcomeStore` takes an `AnalysisOutcome`, and a `Suggestion` is not in one. So a
drafted patch lives as long as the process that drafted it, and the dashboard
cannot show one even though `SuggestedFix` is already on the wire in all three
formats.

*Cost until then:* nothing, because nothing drafts. The decision it defers is a
real one: a suggestion is not a property of an analysis — the same finding can be
drafted twice, by two models, at two prices — so it does not simply become a
field on the stored outcome. It needs either its own table keyed by
`finding_fingerprint`, or an explicit decision that suggestions are ephemeral and
belong in a pull-request comment rather than a database. That is a schema
decision, and a schema designed against nobody's requirements is worse than no
schema — which is the argument phases 4 and 5 both used to defer persistence.

### 49. The golden corpus is specified and empty — *the phase that reopens verification*

`tests/fixtures/corpus/` defines the shape of a precision measurement — paired
repository snapshots, an `expected.json`, positive and negative cases — and
contains a README and no cases. Its own text calls it "the source of the
precision number Veritas claims".

*Cost today:* the claim the whole design rests on — that precision is the
product — is argued from the rules and their abstentions rather than measured
over a corpus. What exists instead is substantial and is not the same thing:
two and a half thousand tests, `hazards.findings.json` (twenty findings, no
breaks, over a fixture where every construct looks verifiable), and snapshots
pinning extraction, comparison, verification, both CLI formats, both GitHub
renderings, seven API responses and two prompts. Filling it is phase 3's work — each case is a pair of
repositories and a judgement about what *should* be found — and it was
deliberately kept out of phase 8, where it would have been a release task done
by somebody optimising for a release. Recorded as a limitation rather than an
omission ([limitations](limitations.md#evidence-about-veritas-itself)).

### 50. Publishing to PyPI has never run — *the first release that needs it*

`.github/workflows/release.yml` has a `publish-pypi` job guarded by a `pypi`
deployment environment. This project has no registry credentials, so the job has
never executed and neither has `pypa/gh-action-pypi-publish` in this
configuration.

*Cost until then:* the release process is verified end to end up to *attaching
artefacts to a GitHub release* — build, clean-environment install, version
agreement, and an analysis run by the installed wheel are all exercised on every
pull request. Everything past that point is code that has been read and not run.
Installation instructions therefore name a git tag rather than a package name,
which is honest and slightly more work for a user. The first release that turns
the job on should be watched rather than assumed.

### 51. Performance is measured on one machine — *unscheduled*

Every number in [performance](performance.md) was taken on one Windows 11
laptop. There is no Linux measurement, no macOS measurement, and no CI
measurement — and CI is where most users' Veritas will actually run. The largest
workload is 1000 modules.

*Cost until then:* linearity to 1000 modules is evidence for 2000, not for
100,000, and Windows Defender's read-time scanning is a cost a Linux runner does
not pay, so the absolute numbers are pessimistic by an unknown amount.
`.github/workflows/benchmark.yml` can be dispatched to produce a Linux figure,
and deliberately gates nothing: hosted-runner timings vary by more than the
effects worth detecting, and a benchmark that fails a build for that reason gets
deleted rather than fixed. Closing this means a machine that is the same machine
every time, which is a piece of infrastructure rather than a code change.

### 52. The dashboard has no screenshots — *unscheduled*

`README.md` and `examples/README.md` describe the analysis explorer's six
screens and show none of them. Capturing one needs a Node build, a populated
database and a running API.

*Cost today:* a reader deciding whether the dashboard is worth deploying has to
read a description of it or run it. The reason it was not done in phase 8 is the
one this project exists to make: a screenshot is documentation that no test can
verify and no rule can check, and a stale screenshot is exactly the failure
Veritas detects everywhere else. Closing it means either accepting that cost
deliberately or generating the images in CI from a seeded database, which is a
build step and an artefact to keep in sync.

### 53. Comment ownership needs an identity to be configured — *the phase that wires the workflow*

`PullRequestPublisher.identity` is the login Veritas posts as. Set, a fingerprint
marker is honoured only on a comment that login wrote, and a forged one is
ignored. Unset — the default — a marker alone is still accepted, which is the
behaviour 1.0.0 shipped.

*Why it defaults to permissive:* the alternative is refusing every marker whose
author cannot be attributed, which in an unconfigured deployment means Veritas
does not recognise **its own** comments and posts them again on every push. A
bot that repeats itself is a bot that gets muted, which is the failure this
whole surface is designed around.

*Cost until then:* a pull-request author can compute a finding's fingerprint —
every input to it is text they wrote — and post a comment carrying the marker
before Veritas runs. The finding is then treated as already reported and no
comment is posted for it. **The check run still fails**, because its conclusion
is read from `AnalysisReport.broken` and never from comments, so the merge gate
holds; what is lost is the reviewer-facing explanation. Closing it means the
phase that wires the workflow into a deployment supplying `identity`, or a
`GET /user` lookup that App installation tokens cannot make
([debt 26](#26-the-app-cannot-authenticate-as-an-app--unscheduled)).
Both directions are pinned by `tests/test_security.py`.

### 54. The git provider cannot answer a file's size without reading it — *unscheduled*

`SourceProvider.size` lets a caller refuse an oversized file before it is read.
`LocalSourceProvider` answers it from `stat`; `GitSourceProvider` does not
override it, so a pull-request analysis still reads a blob in full and checks
the ceiling afterwards.

*Cost until then:* the memory bound is real for the command line and the
dashboard, and unchanged for the pull-request path — a repository can still
commit one very large text file and have it fully resident before it is
rejected. Closing it means a second long-lived `git cat-file --batch-check`
process, which changes the "constant number of git processes" property the
architecture documents, or reading the size out of the existing batch header and
draining the payload in chunks. Neither is worth doing before a measurement says
the pull-request path is the one at risk.

### 55. Webhook deliveries are not replay-protected — *outside the current threat model*

`X-GitHub-Delivery` is not read and no nonce or timestamp is kept, so a captured
signed delivery can be replayed indefinitely. Each replay costs a full analysis.

*Why it is not fixed:* the receiver is deliberately stateless — it takes headers
and bytes and returns a decision, which is what lets it mount inside any server
([ADR 0008](adr/0008-github-workflow-integration.md)). Replay protection needs a
store with an eviction policy, which is a design decision about a deployment
that does not exist yet, and the attack needs a position from which a valid
signed delivery was captured. Recorded rather than half-built.

### 56. A hardlink can reach outside the repository — *outside the current threat model*

`LocalSourceProvider` skips symlinks in both directions; a hardlink to a file
outside the tree is indistinguishable from a regular file, and `resolve()` does
not dereference one.

*Cost today:* nothing reachable through the threat model. Git cannot store a
hardlink, so a malicious *repository* cannot carry one — it requires an attacker
who already has write access to the filesystem being analysed, at which point
reading a file through Veritas is the least of it. Closing it means comparing
`st_dev`/`st_ino` link counts on every file, which costs a `stat` per file for a
threat nobody in the model can mount.

### 57. The API has no rate limit and no request-size limit — *the deployment's job, not enforced*

`POST /analyses` runs a full analysis with no authentication, no concurrency cap
and no body ceiling; nothing bounds how often it may be called.

*Cost today:* bounded by the defaults rather than by code — the API binds
loopback, `POST /analyses` does not exist without `VERITAS_REPOSITORY_ROOT`, and
[deployment](deployment.md#3-the-analysis-explorer) requires an authenticating
proxy in front of it. That makes this the reverse proxy's job in every
configuration the project documents, and enforcing it in-process would duplicate
a control the deployment already has. It becomes Veritas' problem the day the
dashboard grows authentication, which is out of scope for 1.x.

## Conventions

- Every public component has tests. `pytest`, `mypy --strict` and `ruff` all
  pass before a phase is called complete; coverage floor is 90%.
- `ruff check` runs over the repository; `ruff format --check` runs over
  `FORMATTED_PATHS` in `tools/release.py`, which CI and pre-commit both read and
  a test asserts they agree on (debt 24).
- Performance changes need a before and an after from one machine, taken with
  `python -m tools.benchmark`. **No timing assertion belongs in the suite.**
- Golden snapshots regenerate with
  `.venv/Scripts/python -m tests.regenerate_golden` — then the diff is read
  before it is committed. That includes the two CLI renderings under
  `tests/fixtures/cli/`, the two GitHub renderings under `tests/fixtures/github/`,
  the seven dashboard responses under `tests/fixtures/api/` and the two prompts
  under `tests/fixtures/remediation/`.
- The dashboard has its own gates and its own CI job: `npm run typecheck`,
  `npm run lint`, `npm test` and a production build, all from `web/`.
- Adding a debt entry is cheaper than carrying an undocumented gap. Removing one
  requires the work, not a rewrite of the entry.
