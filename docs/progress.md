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
| 5 | GitHub App, persistence and API | Planned | — |
| 6 | Dashboard | Planned | — |
| 7 | Suggested fixes, hardening | Planned | — |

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

## Technical debt

Known, deliberate, and deferred. Each entry names what is missing, what it costs
while it is missing, and the phase that should close it. Nothing here is a bug:
these are decisions to do less now, recorded so the next author inherits the
reasoning rather than rediscovering the gap.

**Nothing in this register is a licence to optimise on a hunch.** The
performance item exists because there is no measurement; the fix is to measure,
not to tune.

### 1. ~~`AnalysisReport` carries no diagnostics~~ — *answered in phase 4, not closed*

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

### 7. No performance measurement — *unscheduled*

There is no benchmark, no budget, and `analysis_timeout_seconds` is configured
but unenforced by this layer. Known allocation-heavy paths exist — source is
UTF-8 encoded twice per file, body hashing decodes every leaf token individually
— but **none of this has been measured, and none of it should be changed until
it is.**

*Cost until then:* the only bound on a pathological repository is
`max_file_bytes`. The first step is a benchmark against a real repository, not a
rewrite. Phase 2 added a second full parse of every `.py` file — once for
symbols, once for docstrings — which makes the measurement more worth taking and
is still not a licence to optimise before it exists.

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

### 17. The CLI cannot compare two revisions — *phase 5*

`LocalSourceProvider.changed_paths` refuses, so every CLI run is a full scan.
Nothing renders a `because:` line, `V006` and `V008` prove nothing, and the
headline output in the README is produced by the engine rather than by the
command.

*Cost until then:* recall on a local run is lower than the engine's ceiling, and
the one field that names the author's actual edit is unreachable from the surface
most people will use first. Closing it means a version-control adapter — a
subprocess or a git library, a revision-parsing dialect, and a second failure
mode in the layer that decides what the oracle is built from. It belongs beside
the forge adapter, not bolted onto the file walker.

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

### 20. The repository is named after a directory — *phase 5*

`AnalysisTarget.repository` comes from the resolved directory name, and there is
no `--repository` flag. `veritas analyze .` inside a checkout called `work`
produces a report identified as `work`.

*Cost until then:* a JSON report is harder to attribute than it looks, which
matters the moment two runs are stored together. Closing it is one option and one
line — deliberately deferred to the phase where a store or a forge supplies the
real identity, so the flag is designed against a consumer rather than a guess.

### 21. `--include` matches a string prefix, not a path prefix — *unscheduled*

`--include src` also matches `srcgen/`, because both this provider and the
in-memory fake implement the port's `prefixes` argument as `str.startswith`.

*Cost today:* an over-broad selection is analysed, never a wrong verdict — every
finding still cites the file it came from. Fixing it means changing the port's
contract for every implementation at once, which is a phase 0 decision rather
than a CLI one.

### 22. Two wirings of the same pipeline exist — *unscheduled*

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

### 23. Two serialisation shapes exist — *unscheduled*

`tests/golden.py` serialises symbols, claims and findings for the snapshots;
`veritas.cli.render.json_report` serialises a whole outcome as the product's wire
format. They describe overlapping objects in different shapes, and a reader will
assume they agree.

*Cost until then:* nothing today — the snapshot serialiser exists to fail when
the engine changes, and the wire format exists to be consumed, so coupling them
would make a phase 3 regression net depend on a phase 4 format decision. Revisit
if a second product consumer needs the snapshot shape, or the reverse.

### 24. Local `ruff` and the pinned `ruff` disagree — *unscheduled, pre-existing*

`.pre-commit-config.yaml` pins `ruff-pre-commit` at `v0.8.4`; the development
virtualenv has 0.16.1. `ruff check` passes under both. `ruff format --check`
does not: the newer formatter would rewrite files across phases 0 to 3.

*Cost until then:* formatting is not actually enforced, and whichever version
runs first decides the diff. Fixing it means bumping the pin and reformatting the
tree in one commit that touches frozen phases, which is a decision rather than a
cleanup. **Nothing in phase 3 reformatted a frozen file.**

## Conventions

- Every public component has tests. `pytest`, `mypy --strict` and `ruff` all
  pass before a phase is called complete; coverage floor is 90%.
- Golden snapshots regenerate with
  `.venv/Scripts/python -m tests.regenerate_golden` — then the diff is read
  before it is committed. That includes the two CLI renderings under
  `tests/fixtures/cli/`.
- Adding a debt entry is cheaper than carrying an undocumented gap. Removing one
  requires the work, not a rewrite of the entry.
