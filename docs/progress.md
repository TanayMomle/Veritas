# Progress

Where Veritas is, and what it owes. Phases land in order; each is reviewed
before the next begins.

## Phases

| Phase | Scope | Status | Landed |
| --- | --- | --- | --- |
| 0 | Domain contracts, shared kernel, tooling | ✅ Complete | `e78e472` |
| 1 | Code intelligence — symbol table, semantic diff | ✅ Complete | `752b6db` |
| 2 | Claim extraction — Markdown and docstrings | ✅ Complete | `706c200` |
| 3 | Verification rule engine | Next | — |
| 4 | Persistence, API and CLI | Planned | — |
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

## Phase 3 — the contract it inherits

The verification engine is bound by one invariant, and it is not negotiable.

**Every finding carries four things: a claim, evidence, a reason, and a verdict.**
No verdict may exist without deterministic evidence.

The frozen domain model already expresses all four, so this needs no change to
`Finding`:

| Required | Field | Already enforced by |
| --- | --- | --- |
| Claim | `Finding.claim` | construction |
| Evidence | `Finding.evidence` | `VERIFIED_BROKEN` is rejected with none |
| Reason | `Finding.changes`, rendered through `message` | — |
| Verdict | `Finding.verdict` | `VERIFIED_BROKEN` is rejected for `PROSE` claims |

The reason is a `SemanticChange` — the `because:` line is *derived* from the
diff, never written as prose by a rule.

Two prohibitions follow, and both are about what a rule may look at:

- **Documentation text is never compared directly.** No string distance, no
  fuzzy match, no similarity between a sentence and a signature.
- **Verification operates only on structured claims, semantic changes and
  deterministic evidence.** A rule is a pure function of `(claim, context)`;
  `AnalysisContext` is the complete set of what it may consult.

A rule that cannot answer from those inputs abstains. `UNVERIFIABLE` exists so
that the abstention is visible rather than indistinguishable from correctness.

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

### 3. `self` and `cls` binding is undecided — *phase 3*

Both are indexed as ordinary parameters, because both are written in the
signature. Documentation writes `client.fetch(url)` and `Client.method(x)`,
where the receiver is already bound.

*Cost until then:* **this is the phase 1 gap most likely to produce a false
positive.** A signature verifier that compares a documented call to
`Signature.parameters` naively will mismatch by one argument on every method.
Phase 3 must decide where binding is applied — in the verifier, not in the
parser, which should keep reporting what is written.

### 4. `__all__` does not affect publicity — *phase 3*

`Symbol.is_public` follows the underscore convention and inherits down the scope
chain. A module that exports a deliberately narrow `__all__` is not respected,
and a re-export in a package `__init__.py` is not indexed under the name it is
re-exported as.

*Cost until then:* documentation writing `mypkg.Client` for a symbol whose
qualified name is `mypkg.client.Client` will not resolve — the suffix index does
not cover it. Phase 3 needs an answer before an existence rule can fire safely.

### 5. CLI flags are not extracted — *phase 3*

`SymbolKind.CLI_FLAG` exists and nothing produces one. Finding `add_argument`
and `click.option` calls means reading function bodies, which the adapter
deliberately does not walk.

*Cost until then:* documented command-line flags cannot be verified at all.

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

### 8. Claims can name things the repository never owned — *phase 3*

**This is the phase 2 gap most likely to produce a false positive.** Extraction
drops references rooted in a builtin or a standard-library module, and it
rewrites a receiver the snippet bound itself (`client = Client(...)` makes
`client.fetch` into `Client.fetch`). Two cases survive both filters:

- a **third-party** call in an example — `requests.get(url)`, `np.array(x)` —
  which is a real interface that is simply not this repository's;
- a **receiver nobody constructs**, typically a doctest using a fixture, whose
  claims name `client.fetch` and resolve to nothing.

*Cost until then:* an existence rule that reads "absent from the symbol table"
as "documented symbol deleted" fires on every one of them. Phase 3 needs a
scoping answer first — most likely "only report a break when the reference's
root is a package this repository declares". `SymbolLinker` already reports
`UNKNOWN` per claim, so the size of the problem is measurable before the rule is
written rather than discovered from it.

### 9. Routes documented without a handler are not claimed — *phase 3*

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

### 10. Claim identity does not distinguish `target` — *phase 3 or 0*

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

## Conventions

- Every public component has tests. `pytest`, `mypy --strict` and `ruff` all
  pass before a phase is called complete; coverage floor is 90%.
- Golden snapshots regenerate with
  `.venv/Scripts/python -m tests.regenerate_golden` — then the diff is read
  before it is committed.
- Adding a debt entry is cheaper than carrying an undocumented gap. Removing one
  requires the work, not a rewrite of the entry.
