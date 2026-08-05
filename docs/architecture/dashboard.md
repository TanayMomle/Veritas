# Dashboard

Veritas' second reader. The first is a terminal, the second is a pull request,
and this is a browser — and all three render findings the engine already decided.

Rationale: [ADR 0009](../adr/0009-dashboard-and-persistence.md).

## Shape

```mermaid
flowchart LR
    subgraph browser["web/ (React)"]
        CAPS[capability provider] --> ROUTES[six routes]
        ROUTES --> TABLE[findings explorer]
    end
    subgraph api["veritas.api"]
        R[routers] --> Q[queries · statistics]
        R --> M[mapping]
        R --> S[service]
    end
    subgraph analysis["veritas.analysis"]
        P[AnalysisPipeline]
        PORT[OutcomeStore]
    end
    STORE[adapters.storage.sqlite]

    browser -->|HTTP| api
    S -->|run| P
    R --> PORT
    P --> PORT
    STORE -.implements.-> PORT
```

Two properties are enforced by `tests/test_architecture.py` rather than by
convention, and they are the same two phase 5 put on the forge adapter:

| Invariant | Test |
| --- | --- |
| The API cannot import the verification, code or docs engines | `test_the_api_never_derives_a_finding` |
| The API reaches the engine only through `AnalysisPipeline.run` | `test_the_api_runs_the_pipeline_rather_than_the_stages` |
| Only `mapping.py` builds a response from a domain model | `test_only_the_mapping_module_projects_a_domain_model` |
| `OutcomeStore` stays out of `veritas.core` | `test_the_storage_port_does_not_live_in_the_core` |

The third is the one that makes *"the dashboard computes nothing"* checkable
rather than asserted: there is one file to read.

## Persistence

`OutcomeStore` (`veritas.analysis.storage`) is four methods over an
`AnalysisOutcome`, so the diagnostics travel with the report they qualify. It is
**not** `ReportStore`: that port takes a report, and a report cannot carry a
`Diagnostic` without moving the type into the core and rewriting three frozen
phases. `ReportStore` is superseded and left in place, unimplemented.

Two implementations, and the same conformance suite runs against both:

| Implementation | Keeps | Needs |
| --- | --- | --- |
| `SqliteOutcomeStore` | A file, WAL, one writer | Nothing — `sqlite3` is standard library |
| `InMemoryOutcomeStore` | The process | Nothing |

**Columns index; the document is the truth.** `repository`, `head_revision` and
`started_at` exist so a page can be found without decoding every row. Nothing
derived from a finding is stored beside the findings — a counter written next to
the report it counts is a counter that can disagree with it.

`decode(encode(outcome)) == outcome` is asserted over the golden outcome, and a
stored fingerprint that no longer derives is refused as corruption rather than
served under an identifier no saved link resolves to.

## The API

Everything is under `/api`. Responses are stable DTOs, versioned apart from the
domain models, declared in `veritas/api/schemas/` and built only in
`veritas/api/mapping.py`.

| Endpoint | |
| --- | --- |
| `GET /capabilities` | Six optional behaviours, each with the reason it is on or off |
| `GET /health` | Status, versions, capabilities — answered without touching the store |
| `GET /repositories` | Every repository a stored analysis was filed under |
| `GET /analyses` | History. `repository`, `head_revision`, `limit`, `offset` |
| `GET /analysis/{id}` | Target, counters, **every** diagnostic, the top findings |
| `GET /findings` | One analysis, searched, filtered, sorted, paged |
| `GET /finding/{id}` | One finding, whole. `id` is `{analysis_id}:{fingerprint}` |
| `GET /statistics` | Trend over history; breakdowns of the latest analysis |
| `POST /analyses` | Analyse a named repository now. Off unless a root is configured |

A finding's identifier qualifies the fingerprint with the run, because
`Finding.fingerprint` repeats across runs by design — that is what lets a
pull-request comment be updated rather than duplicated.

Every failure is one body shape, and the status distinguishes the two things a
client must tell apart: a 4xx means the request was wrong, a 503 means this
deployment cannot serve it and the message names the setting, a 500 means Veritas
has a bug. That is the exit-code argument of
[ADR 0007](../adr/0007-cli-report-surface.md) §4 on a different wire.

## What the dashboard will not do

**Findings are scoped to one analysis.** There is no search across stored
history. A finding that survives four pushes exists in four analyses, so a
cross-history result set would show one stale sentence four times and the
reader's next question — *which one is current* — would have no answer on the
page.

**No statistic is a score.** Every number is a count of findings that link back
to the findings it counts. A number a reader cannot trace to a list would be the
first thing in Veritas that cannot be defended.

**Search is substring matching.** Case-folded, over the fields the dashboard
renders, with no ranking and no embedding. A reader who types `timeout` must be
able to predict which rows come back.

**No authentication, no accounts, no comments, no themes.** Absent rather than
half-built. The process binds loopback by default for that reason.

## The browser

`web/` — React, TypeScript, Vite, Tailwind, shadcn/ui primitives, TanStack Query
and Table, React Router. Six routes: repositories, one repository's history, one
analysis, the findings explorer, one finding, statistics.

**It is capability-driven.** `GET /capabilities` is read once at boot, and a
surface the deployment cannot support renders the API's own sentence about why —
verbatim. The client never writes an explanation of its own; two accounts of one
deployment would disagree the first time a setting changed.

**Searching, filtering, sorting and paging all happen on the server.** TanStack
Table renders and nothing else. A table that filtered the fifty rows it happens
to hold would quietly disagree with the count beside it.

The counters come before the findings on every screen, for the reason the CLI
prints them first: *zero findings* over a repository where three files failed to
parse is not a clean bill of health.

## Running it

```bash
pip install -e ".[parsing,service]"
VERITAS_DATABASE_URL=sqlite:///./veritas.db veritas-api
```

```bash
cd web && npm install && npm run dev
```

| Variable | Default | |
| --- | --- | --- |
| `VERITAS_DATABASE_URL` | `sqlite:///./veritas.db` | `memory://` keeps nothing, and says so |
| `VERITAS_REPOSITORY_ROOT` | — | Unset means `POST /analyses` is not offered |
| `VERITAS_API_HOST` | `127.0.0.1` | |
| `VERITAS_API_PORT` | `8000` | |
| `VERITAS_API_ORIGINS` | — | Only needed when the SPA is served from another origin |

The Vite dev server proxies `/api`, so the browser stays on one origin and no
CORS header is needed for the ordinary case.
