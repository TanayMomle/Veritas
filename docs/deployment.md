# Deployment

Four ways to run Veritas, in the order most people need them. All four run the
same engine over the same pipeline; what differs is who reads the answer.

Configuration is environment variables only — there is no configuration file
([debt 19](progress.md#19-renderers-have-no-colour-and-the-cli-has-no-configuration-file--unscheduled)).
The full table is in [the README](../README.md#configuration).

```mermaid
flowchart TD
    subgraph one["1. CI gate"]
        JOB[Actions job] --> CLI1[veritas analyze] --> EXIT[exit code]
    end
    subgraph two["2. Pull request"]
        HOOK[webhook] --> RECV[receiver mounted in your app] --> GH[review + check run]
    end
    subgraph three["3. Dashboard"]
        PROXY[authenticating proxy] --> API[veritas-api] --> DB[(SQLite)]
        BUNDLE[static web bundle] --> PROXY
    end
    subgraph four["4. Local"]
        DEV[developer] --> CLI2[veritas analyze .]
    end
```

## 1. As a CI gate

The smallest useful deployment, and the one with no state, no server and no
credentials. Veritas runs against the checkout the job already made and its exit
code is the gate.

```yaml
- uses: actions/checkout@v4
- uses: actions/setup-python@v5
  with:
    python-version: "3.12"
- run: pip install "veritas[parsing] @ git+https://github.com/veritas-dev/veritas@v1.0.0"
- run: veritas analyze .
```

Exit `1` means documentation is broken; anything `≥ 2` means Veritas could not
answer, which is a different problem with a different owner. A job that treats
non-zero as failure is correct without knowing the difference; one that wants to
distinguish them tests for exactly `1`.

Worth knowing before you turn this on:

- **A CLI run is a full scan.** There is no base revision, so a deleted symbol
  and a broken example abstain rather than report
  ([debt 17](progress.md#17-the-cli-cannot-compare-two-revisions--partly-closed-in-phase-5)).
  Use the pull-request deployment if you want those.
- **Start with `--fail-on none`** for a week and read what it finds before you
  let it block a merge.
- `--include` narrows the analysis to a subtree; `--format json --output
  report.json` gives the job an artefact.

A ready-to-copy workflow is in
[`examples/workflows/ci-gate.yml`](../examples/workflows/ci-gate.yml).

## 2. On a pull request

This is where Veritas has two revisions and therefore where it is strongest:
`V006`, `V008` and the `because:` line all need a base.

Veritas ships a **receiver, not a server**. `veritas.adapters.github.webhook`
takes headers and a body and returns a decision, so it mounts inside whatever
already serves HTTP for you — FastAPI, Flask, a Lambda handler. That is
deliberate ([ADR 0008](adr/0008-github-workflow-integration.md)): choosing your
web framework, your TLS and your process manager is not Veritas' business.

What you supply:

| Thing | Why |
| --- | --- |
| A checkout of the repository, with both revisions present | `GitSourceProvider` reads; it never clones or fetches ([debt 27](progress.md#27-veritas-cannot-obtain-a-repository--unscheduled)) |
| A webhook secret | HMAC verification, before the payload is parsed |
| A token with `pull-requests: write` and `checks: write` | Veritas mints nothing ([debt 26](progress.md#26-the-app-cannot-authenticate-as-an-app--unscheduled)) |

The check-run conclusion is the same policy as the exit code: a proven break
fails it and nothing else can. `LIKELY_STALE` never blocks. An analysis that
could not finish reports `cancelled` rather than `failure`.

Every comment carries a hidden fingerprint marker, and that marker is the only
thing the bot recognises as its own — a human's reply is never edited, deleted
or counted. Because `Finding.fingerprint` excludes line numbers, a second push
comments once.

## 3. The analysis explorer

Two processes: an API and a static bundle.

```bash
VERITAS_DATABASE_URL=sqlite:///var/lib/veritas/veritas.db \
VERITAS_REPOSITORY_ROOT=/srv/repositories \
VERITAS_API_ORIGINS=https://veritas.internal.example \
veritas-api
```

```bash
cd web && npm ci && npm run build   # produces web/dist, serve it with anything
```

**Put an authenticating proxy in front of it.** There is no login, no session
and no per-user authorisation; the defaults are chosen so that the unsafe
configuration is one you have to type:

| Setting | Default | What changing it means |
| --- | --- | --- |
| `VERITAS_API_HOST` | `127.0.0.1` | Binding `0.0.0.0` publishes an unauthenticated API |
| `VERITAS_API_ORIGINS` | unset | No cross-origin browser request is allowed until you name one. There is no wildcard |
| `VERITAS_REPOSITORY_ROOT` | unset | Without it, `POST /analyses` does not exist. With it, analyses are restricted to repositories beneath that directory — a name, never a path |

The dashboard reads `GET /capabilities` and renders the reason a surface is
unavailable, so a deployment that has not set `VERITAS_REPOSITORY_ROOT` shows
that sentence rather than an empty table.

### The database

`sqlite3` and `json`, no ORM, no extra to install. One file.

- **Placement.** Give it a directory the service account owns. It holds
  documentation excerpts and code locations from the repositories analysed.
- **Backup.** Stop the process, or use `sqlite3 veritas.db ".backup out.db"`.
  WAL mode means `veritas.db-wal` and `veritas.db-shm` exist beside it; copying
  the main file alone while a writer is active is not a backup.
- **Concurrency.** Many readers, one writer. Two `veritas-api` processes over
  one file is not a configuration any test exercises
  ([debt 39](progress.md#39-concurrent-access-to-the-store-is-asserted-sequentially--unscheduled)).
- **Retention.** Nothing prunes. An analysis is one JSON document plus six
  indexing columns; delete old rows yourself if the file grows.
- `memory://` keeps nothing past the process, and the dashboard says so instead
  of showing an empty history.

### Upgrading and rolling back

The schema is versioned with `PRAGMA user_version`, and a file written by a
different version is **refused rather than migrated**. There is no migration
tooling in 1.0, so:

1. Back the file up before upgrading.
2. If the new version refuses it, the rollback is the old binary and the old
   file — nothing was rewritten.
3. To start clean, point `VERITAS_DATABASE_URL` at a new path. Stored analyses
   are a record, not state the engine depends on.

## 4. Locally

```bash
pip install "veritas[parsing] @ git+https://github.com/veritas-dev/veritas@v1.0.0"
veritas analyze .
```

Offline, no database, no network. `--verbose` shows the claims nothing could
verify, which is usually the more interesting half of the first run.

## Sizing

Measured, not estimated: see [performance](performance.md) for the numbers and
the machine they were taken on. In short — a full scan of a few hundred files
takes low single-digit seconds and holds tens of megabytes, cost grows close to
linearly with the number of modules, and a two-revision comparison costs about
1.45× a single scan because both revisions are indexed
([debt 29](progress.md#29-a-pull-request-indexes-the-whole-repository-twice--unscheduled)).

There is no in-process wall-clock limit
([debt 18](progress.md#18-analysis_timeout_seconds-is-still-unenforced--unscheduled)),
so run analysis somewhere that has one of its own.

## Remediation, if you turn it on

Off by default, and it is the only thing here that spends money.

```bash
VERITAS_REMEDIATION_ENABLED=true \
VERITAS_LLM_PROVIDER=ollama \
VERITAS_LLM_MODEL=llama3.1 \
VERITAS_LLM_BASE_URL=http://127.0.0.1:11434 \
veritas-api
```

Ollama is keyless and local, so nothing leaves the machine. The other three
providers need `VERITAS_LLM_API_KEY` and send one prompt per proven break —
[what that prompt contains](security.md#what-leaves-the-machine) is worth
reading before enabling it on a private repository.

Note that **no shipped surface calls remediation yet**
([debt 41](progress.md#41-remediation-has-no-production-caller--the-phase-that-reopens-a-surface)):
enabling it makes `build_remediation` return a stage and makes the dashboard
report the capability. It does not make patches appear.
