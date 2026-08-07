# Architecture overview

Veritas answers one question: **is this documentation still true?**

Everything below exists to make that answer defensible — a citation with a file
and a line, not a score.

## Layers

```
┌─────────────────────────────────────────────────────────────┐
│  cli            api                                         │  entry points
├─────────────────────────────────────────────────────────────┤
│  adapters       tree-sitter · git · GitHub · SQLite · LLM   │  infrastructure
├─────────────────────────────────────────────────────────────┤
│  analysis       code · docs · linking · verification · fix  │  the engine
├─────────────────────────────────────────────────────────────┤
│  core           models · ports                              │  domain
├─────────────────────────────────────────────────────────────┤
│  shared         config · logging · errors · text · paths    │  leaf kernel
└─────────────────────────────────────────────────────────────┘
```

Dependencies point **downward only**:

| Layer | May import |
| --- | --- |
| `shared` | nothing from `veritas` |
| `core` | `shared` |
| `analysis` | `shared`, `core` |
| `adapters` | `shared`, `core`, `analysis` |
| `cli`, `api` | everything below |

This is enforced by [`tests/test_architecture.py`](../../tests/test_architecture.py),
which parses every module and fails the build on a violation. Adding a layer
means adding a line to the rule table — deliberately, so a new top-level package
is a decision rather than an accident.

Rationale: [ADR 0002](../adr/0002-hexagonal-architecture.md).

## Pipeline

```mermaid
flowchart TD
    SRC[SourceProvider<br/>files at a revision] --> PARSE
    PARSE[LanguageAdapter<br/>tree-sitter] --> HEAD[SymbolTable at head]
    PARSE --> BASE[SymbolTable at base]
    HEAD --> DIFF[Semantic diff]
    BASE --> DIFF
    DIFF --> CHANGES[ChangeSet]

    SRC --> DOCS[Documents]
    DOCS --> EXTRACT[ClaimExtractor] --> CLAIMS[ClaimSet]

    HEAD --> CTX[AnalysisContext]
    CHANGES --> CTX
    CLAIMS --> CTX

    CTX --> VERIFY[ClaimVerifier rules]
    VERIFY --> FINDINGS[Findings]
    FINDINGS --> REPORT[AnalysisReport]
    REPORT --> PUB[ReportPublisher]
    REPORT --> STORE[OutcomeStore]
    FINDINGS -.-> FIX[RemediationService<br/>optional, outside the pipeline]
    FIX -.-> SUG[Suggestion]
```

Stage by stage:

1. **Read** — `SourceProvider` lists and reads files at a revision. A local
   checkout, a GitHub App and an in-memory fixture all satisfy it identically.
2. **Parse** — `LanguageAdapter` turns source into `Symbol`s. Parsers never
   import or execute repository code; analysis runs against untrusted input.
3. **Diff** — two `SymbolTable`s produce a `ChangeSet` of typed
   `SemanticChange`s. Not a text diff: `PARAMETER_RENAMED` is a fact a rule can
   match on, `@@ -88,7 +88,7 @@` is not.
4. **Extract** — `ClaimExtractor` turns documentation into `Claim`s. Extractors
   may be liberal and attach a confidence; they never decide truth.
5. **Verify** — each `ClaimVerifier` is a pure function of `(claim, context)`.
   It abstains unless it can cite the code. Ambiguity is always an abstention.
   The head symbol table decides a verdict; a `SemanticChange` explains it, so
   the stage works identically with or without a base revision.
6. **Remediate** — optional, and **not part of `AnalysisPipeline`**. Drafts
   replacement prose for an already-proven break, over a prompt built
   deterministically from the finding's own citations. It has no channel through
   which to alter a verdict, and four checks stand between a model's answer and a
   patch. A caller runs it after the pipeline, the way the pull-request publisher
   does ([remediation](remediation.md), [ADR 0010](../adr/0010-ai-assisted-remediation.md)).
7. **Report** — one `AnalysisReport` is rendered by the CLI, serialised by the
   API, and published to a pull request. None of them re-derive anything.

`AnalysisPipeline` (`veritas.analysis.pipeline`) is the object that runs stages 1
to 5 in order and folds their two kinds of output into one `AnalysisOutcome` —
the report, plus the diagnostics from every stage. It lives in the engine rather
than in an entry point precisely so that the CLI, the API and the GitHub adapter
share one sequence instead of three. What each of them supplies is the *parts*:
which language adapters, which document sources, which rules.

`run` takes an optional `base_revision`. Given one it indexes both revisions and
compares them, so stage 3 happens and the `ChangeSet` reaches the context; given
none it is the full scan it always was, byte for byte. Documentation is read at
head either way — a base revision is never a source of claims, only of
explanations. The base pass's own diagnostics are reported as a single
`BASE_REVISION_DEGRADED` rather than merged, because a file that failed to parse
at base weakens the *diff*, not the coverage of the answer
([ADR 0008](../adr/0008-github-workflow-integration.md)).

Diagnostics ride beside the report rather than inside it, because `Diagnostic`
belongs to `veritas.analysis` and `AnalysisReport` to `veritas.core`, which may
not import upwards. A consumer that takes only the report loses the record of
what could not be checked — the reasoning, and its cost, is
[ADR 0007](../adr/0007-cli-report-surface.md).

## Entry points

The CLI is the first production interface, and the whole of it is composition:

```
veritas.cli.parser     command line -> AnalyzeOptions
veritas.cli.wiring     adapters + rules -> AnalysisPipeline
veritas.cli.commands   run, render, choose an exit code
veritas.cli.render     AnalysisOutcome -> text or JSON
```

No module under `veritas.cli` decides anything about documentation, derives a
field of a finding, or imports a package outside the standard library — the last
of those is enforced by `tests/test_architecture.py`, because a CLI framework
would be the first runtime dependency Veritas has.

`LocalSourceProvider` (`veritas.adapters.source`) satisfies `SourceProvider` from
a directory on disk. It answers to one revision token, `WORKTREE`, and refuses
`changed_paths`: reconstructing a base revision needs a version-control adapter,
so a CLI run is always a full scan, with the recall cost ADR 0006 documents.

`GitSourceProvider` (`veritas.adapters.git`) is that version-control adapter. It
reads any revision a repository on disk holds and can say what changed between
two, which is what makes `V006`, `V008` and the `because:` line reachable. It
never clones or fetches — obtaining a checkout is somebody else's job.

Its cost in git processes is **constant in the size of the repository**: three
for a single-revision analysis (`rev-parse`, one `ls-tree`, and the long-lived
`cat-file --batch` that streams every blob), and six for a pull request, which
adds the second `ls-tree` and the two `diff` invocations behind `changed_paths`
and `changed_lines`. Ten files or ten thousand, the count is the same.

The **GitHub adapter** (`veritas.adapters.github`) is the second production
interface: webhook in, review and check run out. It calls `AnalysisPipeline.run`
and renders what came back; it computes nothing. Both properties are enforced by
`tests/test_architecture.py`. Details:
[GitHub workflow](github-workflow.md).

The **dashboard** (`veritas.api`, and `web/` in the browser) is the third, and it
is the same shape: it reads stored analyses, renders them as versioned DTOs, and
calls `AnalysisPipeline.run` for the one endpoint that asks for a new one. Four
architecture tests hold it there, including one that permits exactly one module
to build a response from a domain model. Details:
[dashboard](dashboard.md).

`build_pipeline` and `build_provider` live in `veritas.adapters.composition`,
which is the lowest layer both entry points may import. `veritas.cli.wiring`
re-exports them, so the phase 4 surface and its snapshots are unchanged.

## Why the seams are where they are

**Extraction is separate from verification.** Reading prose is uncertain;
deciding truth must not be. Splitting them lets extraction guess while
verification stays conservative — the property [ADR 0001](../adr/0001-deterministic-verification.md)
depends on.

**Remediation is downstream of the verdict, and outside the pipeline.** An LLM
that decides whether documentation is wrong produces unfalsifiable claims. One
that rewrites a sentence to match a signature already proven by the AST produces
a diff a reviewer can check. It is not a pipeline stage because an analysis is
deterministic, offline and free and a model call is none of those — folding it in
would make all three depend on a setting, and the golden corpus depends on all
three.

**Publishing is separate from storage.** Their failure modes differ: a publish
failure is user-visible and recoverable, a storage failure is operational.
Fusing them would force every publisher to care about durability.

**`SourceProvider` is read-only and has three methods.** A narrow port is cheap
to implement and hard to abuse. Writing back to a repository is a different
concern with a different risk profile, and it is not one Veritas has.

## Invariants

Enforced by construction, not by convention:

| Invariant | Where |
| --- | --- |
| A `VERIFIED_BROKEN` finding must cite code | `Finding.__post_init__` |
| Prose claims can never be `VERIFIED_BROKEN` | `Finding.__post_init__` |
| Finding identity excludes line numbers | `Claim.identity` → `Finding.fingerprint` |
| Repository paths cannot escape the repository | `shared.paths.normalize_repo_path` |
| Timestamps are timezone-aware | `AnalysisReport.__post_init__` |
| An ambiguous symbol reference yields every candidate, never a guess | `SymbolTable.resolve` |
| Inner layers cannot import outer ones | `tests/test_architecture.py` |
| The CLI has no third-party dependency | `tests/test_architecture.py` |
| The GitHub adapter cannot compute a finding | `tests/test_architecture.py` |
| The GitHub workflow reaches the engine only via `AnalysisPipeline.run` | `tests/test_architecture.py` |
| The dashboard API cannot compute a finding, and reaches the engine only via `AnalysisPipeline.run` | `tests/test_architecture.py` |
| Exactly one module turns a domain model into an API response | `tests/test_architecture.py` |
| A stored analysis round-trips: `decode(encode(outcome)) == outcome` | `tests/unit/adapters/storage/test_codec.py` |
| The AI subsystem cannot compute a finding, and cannot construct a verdict or its evidence | `tests/test_architecture.py` |
| Only a proven, bounded break may be sent to a model | `remediation/builder.py::eligible` |
| A patch applies at the claim's location, never at one the model chose | `remediation/service.py::draft` |
| The analysis pipeline never runs remediation | `tests/test_architecture.py` |
| A GitHub comment without a Veritas fingerprint marker is never modified | `github/publisher.py::_ours` |
| Exit code 1 means broken documentation; ≥ 2 means no answer | `veritas.cli.exits` |
| One version is authoritative, and the package, the dashboard and the changelog agree with it | `tests/test_release_metadata.py` |
| Release tooling is in the sdist and never in the wheel | `.github/workflows/ci.yml` (`package`) |

## Deliberate boundaries

- **Python first, and deep.** A shallow adapter for five languages produces
  shallow findings in all five. `LanguageAdapter` is the seam that makes the
  sixth a contained change.
- **SQLite, single writer, standard library.** Correct at the scale Veritas
  targets. WAL mode plus one writer; a move to Postgres touches one adapter. No
  ORM: the persisted shape is one JSON document per run plus the columns that
  index it ([ADR 0009](../adr/0009-dashboard-and-persistence.md)), so persistence
  needs no install extra at all.
- **No authentication, no multi-tenancy, no billing.** Out of scope for v1 and
  deliberately absent rather than half-built.

## Further reading

- [Diagrams](diagrams.md) — the canonical end-to-end picture, and an index of
  the others
- [Domain model](domain-model.md) — the vocabulary in detail
- [Code intelligence](code-intelligence.md) — stages 2 and 3 in detail: what the
  Python adapter extracts, what the differ will classify, and what neither will
  guess at
- [Claim extraction](claim-extraction.md) — stage 4 in detail: which constructs
  become claims, what each one is worth, and the far larger set that is
  deliberately left unread
- [Verification](verification.md) — stage 5 in detail: what each rule can prove,
  the three guards that make it safe, and the taxonomy of everything it declines
  to answer
- [GitHub workflow](github-workflow.md) — stage 7 in detail: how a pull request
  becomes a review, how a repository is read, and the honest limit of an inline
  comment
- [Dashboard](dashboard.md) — the third reader: what is persisted, what the REST
  surface exposes, and the several things the explorer deliberately will not do
- [Remediation](remediation.md) — stage 6 in detail: what a model is handed, the
  four checks between its answer and a patch, and why the provider adapters carry
  no dependency
- [Decision records](../adr/) — why each of these choices was made
- [Compatibility](../compatibility.md) · [Deployment](../deployment.md) ·
  [Performance](../performance.md) · [Security](../security.md) ·
  [Limitations](../limitations.md) — what it supports, how to run it, what it
  costs, what it defends against, and what it does not do
