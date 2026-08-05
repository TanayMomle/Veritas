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
| 4 | Persistence, API and CLI | Next | — |
| 5 | GitHub App — webhooks, check runs, review comments | Planned | — |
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

## Technical debt

Known, deliberate, and deferred. Each entry names what is missing, what it costs
while it is missing, and the phase that should close it. Nothing here is a bug:
these are decisions to do less now, recorded so the next author inherits the
reasoning rather than rediscovering the gap.

**Nothing in this register is a licence to optimise on a hunch.** The
performance item exists because there is no measurement; the fix is to measure,
not to tune.

### 1. `AnalysisReport` carries no diagnostics — *phase 4*

`SymbolIndexer` produces `Diagnostic`s and `IndexResult` carries them, but
`AnalysisReport` has no channel for one, so nothing surfaces them to a reader
yet. Adding the field is a change to a frozen phase 0 model and needs its own
decision, taken when the pipeline that assembles a report exists.

*Cost until then:* a caller that ignores `IndexResult.diagnostics` still gets a
silent gap — the exact failure `Diagnostic` was introduced to prevent.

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

### 16. `UNVERIFIABLE` has no presentation filter — *phase 4*

The engine emits a finding for every claim, and on real documentation the
abstentions outnumber everything else. `VerificationResult` partitions by verdict
and `Finding.is_actionable` exists, but nothing yet decides what a reader sees.

*Cost until then:* a caller that renders every finding produces a wall of
abstentions. The counters and the partition are there; choosing the default
belongs with the surface that has a reader.

### 17. Local `ruff` and the pinned `ruff` disagree — *unscheduled, pre-existing*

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
  before it is committed.
- Adding a debt entry is cheaper than carrying an undocumented gap. Removing one
  requires the work, not a rewrite of the entry.
