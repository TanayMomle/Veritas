<h1 align="center">Veritas</h1>
<p align="center"><strong>Keeping documentation honest.</strong></p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/python-3.12%20%7C%203.13-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="Typing" src="https://img.shields.io/badge/mypy-strict-2A6DB2?style=flat-square">
  <img alt="Lint" src="https://img.shields.io/badge/ruff-enforced-D7FF64?style=flat-square">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-555?style=flat-square">
</p>

---

Veritas does not check whether documentation **exists**.
It verifies whether documentation is **still true**.

Linters tell you a function has no docstring. Veritas tells you the docstring is
lying — that the README example calls a parameter that was renamed four commits
ago, that the documented default is `30` while the code says `60`, that the
endpoint in your API guide no longer exists.

It runs on a pull request, before the stale documentation ships.

```
README.md:42  V001-signature-mismatch  Parameter timeout of mypkg.client.Client.fetch was renamed to timeout_s.
  documented: client.fetch(url, timeout=30)
  actual:     client.fetch(url, timeout_s=60)  src/mypkg/client.py:88
  because:    parameter_renamed: mypkg.client.Client.fetch.timeout (timeout -> timeout_s)
```

That output is the whole product thesis. Every field is derived from an abstract
syntax tree, so every field can be defended.

The `because:` line names the edit that made the sentence false, and it needs two
revisions to compare. On a pull request it has them, and the same four fields
arrive as a review comment. `veritas analyze` reads a working tree, which is one
revision — so on the command line it still proves the contradiction and omits the
cause ([debt 17](docs/progress.md#17-the-cli-cannot-compare-two-revisions--partly-closed-in-phase-5)).

## How it works

Veritas is a deterministic verifier with a heuristic assist — never the reverse.

| Stage | Mechanism | Produces |
| --- | --- | --- |
| **Verification** | Tree-sitter symbol table ↔ claim rule engine | `VERIFIED_BROKEN` — reproducible and citable |
| **Linking** | Sentence embeddings, only when prose names no symbol | `LIKELY_STALE` — advisory, never blocking |
| **Remediation** | LLM, only after a break is already proven | A suggested documentation patch |

The language model never decides *whether* documentation is wrong. It only
drafts the fix for a break the AST has already proven. That constraint is the
difference between a tool you can leave switched on and a bot your team mutes in
a week — a false positive on a pull request costs more trust than a missed
finding ever recovers.

**Precision is the product.** See
[ADR 0001](docs/adr/0001-deterministic-verification.md).

### What Veritas can prove

1. **Signature claims** — documented parameters, defaults and return types vs. the real signature
2. **Existence claims** — a documented symbol, module or path that no longer exists
3. **Constant claims** — "the default timeout is 30 seconds", bound to a literal in code
4. **Executable examples** — fenced code blocks parsed and resolved against the current API
5. **Interface claims** — documented HTTP routes vs. their decorators. CLI flags
   have a claim kind and no extractor yet, so they are not verified.

Prose that asserts behaviour ("this function is thread-safe") is not provable
from an AST. Veritas says so, in the verdict, rather than guessing — and it does
the same for everything else it declines: an ambiguous name, a value bound to
another name, a parameter a `**kwargs` signature might still accept. Those come
back `UNVERIFIABLE` with the reason attached, because a coverage gap you can read
is worth more than one you cannot distinguish from a clean bill of health.

## Architecture

```mermaid
flowchart LR
    subgraph adapters["adapters"]
        TS[tree-sitter]
        GH[GitHub App]
        DB[SQLite]
        LLM[LLM provider]
    end
    subgraph engine["analysis"]
        CODE[code intelligence] --> DIFF[semantic diff]
        DOCS[claim extraction] --> LINK[linking]
        DIFF --> VERIFY[verification rules]
        LINK --> VERIFY
        VERIFY --> FIX[remediation]
    end
    subgraph core["core"]
        MODELS[domain models]
        PORTS[ports]
    end
    CLI[cli] --> engine
    API[api] --> engine
    engine --> core
    adapters --> core
```

Hexagonal, with one rule that is enforced by a test rather than by good
intentions ([`tests/test_architecture.py`](tests/test_architecture.py)):

```
veritas.shared    leaf utilities; imports nothing from veritas
veritas.core      domain models and ports; imports only veritas.shared
veritas.analysis  the engine; imports core + shared, never adapters
veritas.adapters  tree-sitter, git, GitHub, SQLite, LLM providers
veritas.cli       the first production interface to the engine
```

The consequence that matters: **the engine has no idea GitHub exists.** It runs
against a local checkout with no network, no webhook tunnel and no database,
which is what makes the golden-corpus test suite possible. The GitHub adapter
calls `AnalysisPipeline` and renders what it returns — it cannot compute a
finding, and a test proves it.

Further reading: [architecture overview](docs/architecture/overview.md) ·
[domain model](docs/architecture/domain-model.md) ·
[code intelligence](docs/architecture/code-intelligence.md) ·
[claim extraction](docs/architecture/claim-extraction.md) ·
[verification](docs/architecture/verification.md) ·
[GitHub workflow](docs/architecture/github-workflow.md) ·
[decision records](docs/adr/)

## Installation

Requires Python 3.12 or newer.

```bash
python -m venv .venv && .venv/Scripts/activate && pip install -e ".[dev,parsing]"
```

The core install has **zero runtime dependencies**. Everything heavier is opt-in:

| Extra | Pulls | Needed for |
| --- | --- | --- |
| `parsing` | tree-sitter | Building symbol tables |
| `service` | FastAPI, SQLAlchemy | Dashboard API and persistence |
| `llm` | anthropic | Suggested fixes |
| `embeddings` | sentence-transformers, torch (~2 GB) | Heuristic prose linking |

The git and GitHub adapters need no extra: `subprocess`, `hmac`, `json` and
`urllib` are all standard library. Reading a repository needs `git` on the path.

`embeddings` is deliberately separable. A CI job that only wants deterministic
verification should not download a deep-learning stack to get it
([ADR 0003](docs/adr/0003-optional-embeddings.md)).

## Usage

```bash
veritas analyze .
```

Analysing a working tree is a **full scan**: every claim is checked from scratch
against the symbol table for that revision. There is no diff, so the two rules
that need one — a deleted symbol, a broken example — abstain rather than guess
([ADR 0006](docs/adr/0006-verification-evidence-and-abstention.md)).

```
veritas 0.1.0  demo@WORKTREE

Repository
  files scanned             1
  files skipped             0
  parse failures            1
  symbols indexed           5
  documents scanned         6
  claims extracted         12

Findings
  verified broken           4
  likely stale              0
  unverifiable              2
  verified consistent       6
  by severity           high 2, medium 2, low 8

docs/guide.md:5  V005-constant-mismatch  demo.client.TIMEOUT is bound to 60, not 30.
  documented: 30
  actual:     60  src/demo/client.py:3

Diagnostics (1)
  src/demo/broken.py:4 parse_failed: File contains a syntax error and was not indexed

4 broken, 0 stale, 2 unverifiable, 6 consistent in 0.01s
```

The counters come before the findings on purpose. "Zero findings" means nothing
without them: it could mean the documentation is honest, or that one file parsed.
The abstentions are counted rather than listed — on real documentation they
outnumber everything else — and `--verbose` prints every one.

| Option | |
| --- | --- |
| `--format text\|json` | JSON is the whole report: every finding, every diagnostic, unfiltered |
| `--output FILE` | Write the report to a file; byte-identical to what stdout would have received |
| `--fail-on broken\|none` | What makes the process exit non-zero. Default `broken` |
| `--include PREFIX` | Restrict the analysis to paths under `PREFIX`. Repeatable |
| `--quiet` | Findings only on stdout, and nothing at all when there are none. Reduced coverage is still warned about on stderr |
| `--verbose` | Every finding, including the claims nothing could verify |

There is no `--fail-on stale` and no severity threshold, deliberately.
`LIKELY_STALE` never blocks, and a severity gate would let policy suppress a
contradiction the symbol table proved.

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Analysed; nothing reached the threshold |
| `1` | Analysed; documentation is broken |
| `2` | Usage error |
| `3` | Configuration error, including a missing install extra |
| `4` | The target could not be read, or the output could not be written |
| `70` | Internal error — a defect in Veritas |
| `130` | Interrupted |

Zero and one mean Veritas answered; anything higher means it did not. A gate that
treats non-zero as failure is therefore correct without understanding the rest,
and one that needs to tell broken documentation from a broken tool tests for
exactly `1`. Progress and logs go to standard error, so `--format json` leaves
standard output holding one parseable document.

## On a pull request

This is where Veritas is meant to run, and the only place it has two revisions to
compare — so it is the only place the `because:` line, and the two rules that
need change evidence, work at all.

```
**V001-signature-mismatch** — verified broken · high

Parameter timeout of mypkg.client.Client.fetch was renamed to timeout_s.

- **Claim:** `client.fetch(url, timeout=30)`
- **Evidence:** documented `timeout=30`, actual `timeout_s=60` at `src/mypkg/client.py:88`
- **Reason:** `parameter_renamed: mypkg.client.Client.fetch.timeout` (`timeout` → `timeout_s`)
```

Four fields, every one read off a `Finding` the engine already decided. There is
no branch in which Veritas writes a sentence of its own about your code.

The check run is the gate, and its conclusion is the same policy as the exit
code: a proven break fails it, and nothing else can. `LIKELY_STALE` never blocks,
there is no severity threshold, and an analysis that could not finish reports
`cancelled` rather than `failure` — "I could not read the repository" and "your
documentation is wrong" have different owners.

Every comment ends with a hidden fingerprint marker, and that marker is the only
thing the bot recognises as its own. **A comment without one is never edited,
never deleted, never counted** — so a reply from a human is safe by construction.
Because `Finding.fingerprint` excludes line numbers, a rebase or an edit above
the line does not produce a second copy: a finding is commented on once, and a
second push is silent.

One honest limit. GitHub accepts an inline comment only on a line inside a diff
hunk — and Veritas' central case, code changed and documentation elsewhere went
stale, is documentation the diff never touched. Those findings go into the
check-run summary in full rather than being dropped
([debt 25](docs/progress.md#25-the-common-case-gets-a-summary-not-a-comment--unscheduled)).

**Reading the repository.** `GitSourceProvider` reads a checkout that already
exists — the one your CI checkout step produced. Veritas never clones, never
fetches and holds no credentials for your code. The number of `git` processes it
spends is constant in the size of the repository — six, whether that repository
has ten files or ten thousand — because one `cat-file --batch` streams every blob
at both revisions instead of a process per file.

What is deliberately absent: no HTTP server (the receiver takes headers and bytes
and returns a decision, so it mounts anywhere), and no App JWT minting — a
credential is injected, which is what a GitHub Actions job already has
([ADR 0008](docs/adr/0008-github-workflow-integration.md)).

## Development

```bash
.venv/Scripts/python -m pytest
```

```bash
.venv/Scripts/python -m ruff check . ; .venv/Scripts/python -m mypy
```

`mypy --strict` covers `core` and `shared` — the layers where a type error is a
wrong finding rather than a crash.

## Configuration

Every setting reads from an environment variable prefixed `VERITAS_`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `VERITAS_LOG_LEVEL` | `INFO` | `CRITICAL`–`DEBUG` |
| `VERITAS_LOG_FORMAT` | `console` | `console` or `json` |
| `VERITAS_DATABASE_URL` | `sqlite:///./veritas.db` | Report storage |
| `VERITAS_MAX_FILE_BYTES` | `1048576` | Skip threshold for generated/vendored files |
| `VERITAS_ANALYSIS_TIMEOUT_SECONDS` | `120` | Per-run wall-clock bound |
| `VERITAS_EMBEDDINGS_ENABLED` | `false` | Heuristic prose linking |
| `VERITAS_REMEDIATION_ENABLED` | `false` | LLM fix drafting |
| `VERITAS_LLM_API_KEY` | — | Required when remediation is enabled |

## Status

Veritas is under active development. Phases land in order; each one is reviewed
before the next begins.

| Phase | Scope | Status |
| --- | --- | --- |
| 0 | Domain contracts, shared kernel, tooling | ✅ Complete |
| 1 | Code intelligence — tree-sitter symbol table, semantic diff | ✅ Complete |
| 2 | Claim extraction — Markdown and docstrings | ✅ Complete |
| 3 | Verification rule engine | ✅ Complete |
| 4 | CLI and reporting | ✅ Complete |
| 5 | **Developer workflow — git, webhooks, check runs, review comments** | ✅ Complete |
| 6 | Dashboard, persistence and API | Planned |
| 7 | Suggested fixes, hardening | Planned |

Phase 5 added one thing to the engine — an optional base revision on
`AnalysisPipeline.run` — and everything else outside it. With `base_revision=None`
the analysis is byte-identical to phase 4's, which is how the CLI's snapshots came
through the phase unchanged.

Persistence and the HTTP API moved again, to phase 6. They were meant to land
beside the forge adapter as their first consumer; the forge adapter turned out not
to need a store, and a schema designed against nobody's requirements is still
worse than no schema.

Python first, and deliberately deep. A shallow adapter for five languages
produces shallow findings in all five; `LanguageAdapter` is the seam that makes
the sixth a contained change.

## Licence

MIT. See [LICENSE](LICENSE).
