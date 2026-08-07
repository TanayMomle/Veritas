# Compatibility

What Veritas 1.0 supports, and what "supported" means for each row. Where a cell
says *works, untested*, it means exactly that: nothing is known to be broken and
no job proves it, which is a weaker claim than the rows above it.

## Python

| Version | Status | Evidence |
| --- | --- | --- |
| 3.12 | ✅ Supported | Full suite in CI on every push; the declared floor |
| 3.13 | ✅ Supported | Full suite in CI on every push |
| 3.14+ | ⚠️ Works, untested | No job runs it; `requires-python = ">=3.12"` does not exclude it |
| ≤ 3.11 | ❌ Not supported | Refused at install: the code uses PEP 695 generic classes (`class Page[T]`) |

## Operating systems

| System | Status | Evidence |
| --- | --- | --- |
| Linux (x86-64) | ✅ Supported | Every CI job runs `ubuntu-latest` |
| Windows 11 (x86-64) | ✅ Supported | Development platform; suite green, three tests skip |
| macOS | ⚠️ Works, untested | No CI job. Nothing platform-specific outside path handling |

The three Windows skips are environmental rather than defects: two need the
symlink-creation privilege, one needs a filesystem that permits a newline in a
filename. Both are properties of the platform being tested against, and the code
paths they cover run on Linux.

Line endings are normalised to LF by `.gitattributes`, so a Windows checkout
produces the same bytes a Linux one does — which is what makes the golden
snapshots portable.

## Languages analysed

| Language | Symbols | Claims | Status |
| --- | --- | --- | --- |
| Python | ✅ tree-sitter symbol table | ✅ docstrings and Markdown | ✅ Supported |
| Everything else | ❌ | Markdown prose only, and it cannot be verified | ❌ Not supported |

Python first and deliberately deep: a shallow adapter for five languages
produces shallow findings in all five. `LanguageAdapter` is the seam that makes a
second language a contained change, and no second implementation ships in 1.0.

Within Python: `.py` only. Stub files (`.pyi`) are not parsed
([debt 6](progress.md#6-pyi-stubs-are-not-parsed--unscheduled)), and CLI flags
are neither extracted nor verified
([debt 5](progress.md#5-cli-flags-are-neither-extracted-nor-verified--unscheduled)).

## Documentation formats

| Format | Status |
| --- | --- |
| Markdown (`.md`) | ✅ A deliberate subset — headings, fenced code, tables, code spans, paragraphs |
| Python docstrings | ✅ Google, NumPy and reST field forms |
| reStructuredText files, AsciiDoc, MDX, HTML | ❌ Not read |

The Markdown scanner does not recognise indented code blocks, setext headings,
HTML blocks, or code spans wrapped across a line break
([debt 11](progress.md#11-the-markdown-scanner-is-a-subset--unscheduled)).

## Install extras

| Extra | Pulls | Needed for | Status |
| --- | --- | --- | --- |
| *(none)* | nothing | The domain core, the outcome store, the LLM providers | ✅ Zero runtime dependencies |
| `parsing` | tree-sitter, tree-sitter-python `>=0.23,<0.26` | Building a symbol table — required for any real analysis | ✅ Supported |
| `service` | FastAPI `>=0.115`, uvicorn `>=0.32`, pydantic `>=2.9` | The dashboard's HTTP surface | ✅ Supported |
| `embeddings` | sentence-transformers `>=3.0` (pulls torch, ~2 GB) | Heuristic prose linking, `LIKELY_STALE` only | ⚠️ Optional, off by default |
| `llm` | nothing — deliberately empty | Kept declared so `pip install veritas[llm]` keeps working | ✅ Supported |
| `dev` | mypy, pytest, pytest-cov, ruff, pre-commit, httpx2 | Running the gates | ✅ Supported |

`git` must be on `PATH` for the git source provider and for anything that
compares two revisions. Nothing else is required at runtime.

## Storage

| Backend | Status | Notes |
| --- | --- | --- |
| SQLite (`sqlite:///path.db`) | ✅ Supported | Standard library `sqlite3`, WAL mode, one writer |
| In-memory (`memory://`) | ✅ Supported | Keeps nothing past the process; the dashboard reports history as unavailable |
| PostgreSQL or any other server | ❌ Not supported | `OutcomeStore` is the seam; no implementation ships |

Concurrency: SQLite in WAL mode admits many readers and one writer. Two
`veritas-api` processes over one file is not a configuration any test exercises
([debt 39](progress.md#39-concurrent-access-to-the-store-is-asserted-sequentially--unscheduled)).

The schema is versioned with `PRAGMA user_version`, and a file written by a
different version is **refused rather than migrated**. There is no migration
tooling in 1.0.

## Dashboard

| Component | Version | Status |
| --- | --- | --- |
| Node | 22 | ✅ CI |
| React | 18 | ✅ |
| Vite | 5 | ✅ Build and dev server |
| Browsers | Current Chrome, Firefox, Safari, Edge | ⚠️ Works, untested — no browser matrix runs |

The dashboard is a static bundle. It is served by Vite in development and by
whatever the operator chooses in production; nothing in Veritas serves it.

## Forge integration

| Target | Status |
| --- | --- |
| GitHub, via a token (`GITHUB_TOKEN` or a PAT) | ✅ Supported |
| GitHub Enterprise | ⚠️ `api_root` exists in code and nothing sets it ([debt 32](progress.md#32-the-workflow-has-no-configuration--unscheduled)) |
| GitHub App authentication | ❌ No JWT minting ([debt 26](progress.md#26-the-app-cannot-authenticate-as-an-app--unscheduled)) |
| GitLab, Bitbucket, Gitea | ❌ Not implemented |

## Model providers

| Provider | Transport | Keyless | Status |
| --- | --- | --- | --- |
| Anthropic | `urllib`, `anthropic-version` pinned | ❌ | ✅ Supported |
| OpenAI | `urllib` | ❌ | ✅ Supported |
| Gemini | `urllib`, `v1beta` pinned | ❌ | ✅ Supported |
| Ollama | `urllib`, local | ✅ | ✅ Supported |

All four are exercised offline against recorded responses. A provider that
changes a response field produces a runtime `IntegrationError` rather than a red
build ([debt 43](progress.md#43-provider-apis-drift-and-the-build-will-not-notice--unscheduled)),
and remediation is off by default.
