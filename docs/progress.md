# Progress

Where Veritas is, and what it owes. Phases land in order; each is reviewed
before the next begins.

## Phases

| Phase | Scope | Status | Landed |
| --- | --- | --- | --- |
| 0 | Domain contracts, shared kernel, tooling | ✅ Complete | `e78e472` |
| 1 | Code intelligence — symbol table, semantic diff | ✅ Complete | `752b6db` |
| 2 | Claim extraction — Markdown and docstrings | Next | — |
| 3 | Verification rule engine | Planned | — |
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

### 2. Grammar node vocabulary is duplicated — *phase 2 or later*

Tree-sitter's *API* is confined to `parsing/treesitter.py` and `parsing/nodes.py`,
but its *node-type strings* (`identifier`, `string`, `block`, …) are declared
privately in six modules under `parsing/python/`.

*Cost until then:* a grammar upgrade means auditing six files instead of one,
and the module docstring's "confined to two modules" claim is true only of the
API. Consolidate into one vocabulary module when a second language adapter or a
grammar bump forces the issue — whichever comes first.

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
rewrite.

## Conventions

- Every public component has tests. `pytest`, `mypy --strict` and `ruff` all
  pass before a phase is called complete; coverage floor is 90%.
- Golden snapshots regenerate with
  `.venv/Scripts/python -m tests.regenerate_golden` — then the diff is read
  before it is committed.
- Adding a debt entry is cheaper than carrying an undocumented gap. Removing one
  requires the work, not a rewrite of the entry.
