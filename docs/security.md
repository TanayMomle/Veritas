# Security

The threat model, and the properties that hold. For reporting a vulnerability,
see [SECURITY.md](../SECURITY.md).

Veritas processes untrusted input by design. Everything it reads — a repository,
a webhook payload, a model's answer — is attacker-influenced in the deployment
it was built for, which is a public repository accepting pull requests from
strangers.

## Trust boundaries

```mermaid
flowchart LR
    subgraph untrusted["Untrusted"]
        REPO[Repository content<br/>source, docs, paths]
        HOOK[Webhook payload]
        ANSWER[Model answer]
    end
    subgraph veritas["Veritas process"]
        PARSE[tree-sitter / ast<br/>parse, never execute]
        VERIFY[Verification rules<br/>pure functions]
        CHECK[Four remediation checks]
    end
    subgraph trusted["Operator-supplied"]
        TOKEN[Forge token]
        KEY[Model API key]
        DB[(SQLite file)]
    end
    REPO --> PARSE --> VERIFY
    HOOK -->|HMAC verified| VERIFY
    ANSWER --> CHECK
    VERIFY --> DB
    TOKEN -.->|injected, never minted| VERIFY
    KEY -.-> CHECK
```

## Repository content is parsed, never executed

No code path imports, executes, evaluates or byte-compiles a file from the
repository being analysed.

- Source is read as bytes and handed to tree-sitter, which is a parser.
- Documented Python snippets are parsed with the standard library's `ast`, whose
  contract is that it builds a tree and does not run anything.
- No `import`, `exec`, `eval`, `compile`, `pickle` or `subprocess` call takes
  repository content as input.

A defect that breaks this is a vulnerability, not a bug.

## Paths cannot escape the repository

Every repository-relative path passes through
`veritas.shared.paths.normalize_repo_path`, which rejects absolute paths, drive
letters, and anything that traverses upward — `../../.ssh/id_rsa` and
`C:\Windows\System32` included. This matters most for the diff parser, which
reads paths out of `git diff` output, and for the local provider, which walks a
directory a user named.

`LocalSourceProvider` does not follow symbolic links out of the root, and
`GitSourceProvider` resolves the working root through `git rev-parse` rather
than assuming the directory it was given.

## Subprocesses

`git` is the only external program Veritas runs. Every invocation is a fixed
argument vector with `shell=False` (`veritas.adapters.git.commands`), so no
revision, path or repository name is ever interpreted by a shell. Three further
properties are enforced there:

- **Revisions are validated before use.** `ensure_revision` refuses anything
  whose first character is not alphanumeric or `_`, because a leading dash is an
  option to git and a revision to us, and refuses whitespace and NUL because
  they are separators in the formats being parsed.
- **`GIT_DIR`, `GIT_WORK_TREE` and their neighbours are stripped** from the
  child's environment. Each overrides `cwd`, so a Veritas run inside a git hook
  or a `git rebase --exec` would otherwise read the outer repository.
- **`GIT_TERMINAL_PROMPT=0`** — a credential prompt cannot block a run, and this
  adapter supplies no credentials to prompt for.

## Webhooks

`veritas.adapters.github.webhook` verifies the `X-Hub-Signature-256` HMAC before
the payload is parsed, using `hmac.compare_digest` — a constant-time comparison,
so a wrong signature leaks no information about the right one. An unsigned or
mis-signed delivery is rejected without being deserialised.

The receiver takes headers and bytes and returns a decision. It is not an HTTP
server: it mounts inside whatever the operator already runs, so Veritas neither
chooses nor terminates TLS. It is also stateless, which means a captured signed
delivery can be replayed
([debt 55](progress.md#55-webhook-deliveries-are-not-replay-protected--outside-the-current-threat-model)).

## A comment's marker is not proof of authorship

Veritas recognises its own pull-request comments by a hidden
`<!-- veritas:fingerprint:… -->` marker. That marker is **not a secret**: the
fingerprint is a digest over the rule id and the claim's own text, and the
author of a pull request wrote both, so it can be computed offline and typed
into a comment by anyone participating in the review.

Set `PullRequestPublisher.identity` to the login Veritas posts as. A marker is
then honoured only on a comment that login actually wrote, and a forged one is
ignored — the finding is commented on normally, and no comment of a human's is
ever edited. Left unset, a marker alone is still accepted, and a pull-request
author can suppress the inline comment for a finding they can predict.

**The merge gate is unaffected either way.** A check run's conclusion is read
from `AnalysisReport.broken` and never from comments, so a forged marker cannot
turn a failing check green — it can only cost the reviewer an explanation. The
reasoning, and why the permissive default was kept, is
[debt 53](progress.md#53-comment-ownership-needs-an-identity-to-be-configured--the-phase-that-wires-the-workflow).

## Credentials

**Veritas mints nothing and stores nothing.** A forge token is injected through
`TokenProvider`; a model key is read from `VERITAS_LLM_API_KEY`. Neither is
written to a report, a comment, a check run, a log line or a stored analysis.

`Settings.llm_api_key` is declared `repr=False`, so a settings object in a
traceback or a debug log does not print the key.

Consequences worth knowing:

- Veritas acts with the full authority of the token it is given. In a GitHub
  Actions job that is the job's `GITHUB_TOKEN`, whose scope the workflow
  controls — grant `pull-requests: write` and `checks: write`, nothing more.
- There is no App JWT exchange, so one process serves one credential
  ([debt 26](progress.md#26-the-app-cannot-authenticate-as-an-app--unscheduled)).

## What leaves the machine

An analysis is **offline**. No network call is made by the CLI, the engine, the
store or the dashboard's read paths.

Two subsystems talk to a network, both explicitly:

| Subsystem | Talks to | Sends |
| --- | --- | --- |
| GitHub adapter | `api.github.com` | Findings, as comment and check-run bodies |
| Remediation (**off by default**) | The configured provider | One prompt per proven break |

A remediation prompt contains: the rule id, the verdict, the rendered message,
the evidence, the cause, and **the documentation text at the claim's own
location** — bounded by `MAX_CLAIM_LINES`. It does not contain the repository,
the symbol table, other findings, or any file the claim does not live in. The
prompt is a pure function of the finding and is pinned by snapshots in
`tests/fixtures/remediation/`, so what would be sent is something a reviewer can
read in a diff rather than infer.

If that is unacceptable, `VERITAS_REMEDIATION_ENABLED=false` — the default — and
nothing is sent. Ollama is the keyless provider and can be pointed at a model on
the same machine, in which case nothing leaves it at all.

## The dashboard has no authentication

Stated plainly because it is the property most likely to be misread as an
oversight. There is no login, no session, no API key and no per-user
authorisation. Instead:

- `VERITAS_API_HOST` defaults to `127.0.0.1`. Reaching the dashboard from
  another machine requires an operator to change that, deliberately.
- `VERITAS_API_ORIGINS` is unset by default, so no cross-origin browser request
  is permitted until one is named. There is no wildcard.
- `POST /analyses` names a repository **beneath a configured root**, never a
  path, and the endpoint does not exist unless `VERITAS_REPOSITORY_ROOT` is set.
  A request cannot cause Veritas to read an arbitrary directory.

Exposing the dashboard means putting an authenticating reverse proxy in front of
it. [Deployment](deployment.md#3-the-analysis-explorer) says how.

## Storage

`SqliteOutcomeStore` uses `sqlite3` with parameterised statements throughout; no
SQL is built from user input. The schema is versioned with `PRAGMA
user_version`, and a database written by a different version is **refused rather
than migrated** — a store that half-understands its own file is worse than one
that stops.

The database file holds analysis results, which include documentation excerpts
and code locations from the repositories analysed. A database Veritas creates is
narrowed to its owner (`0600`); one that already exists keeps whatever
permissions it was given, so an operator who widened them deliberately is not
overruled. Windows implements only the read-only bit, so there the directory's
own permissions are the control.

## Supply chain

The core install has **zero runtime dependencies**, and a CI job asserts that a
bare `pip install .` pulls in no torch, no tree-sitter, no FastAPI and no vendor
SDK. Persistence and all four model providers are standard library, so the
attack surface of a default install is Python's own.

Optional extras are version-bounded (`tree-sitter>=0.23,<0.26`,
`fastapi>=0.115`). The four LLM adapters use no vendor SDK at all — forty lines
of `urllib` each — which was chosen partly for this reason
([ADR 0010](adr/0010-ai-assisted-remediation.md)).

Releases are built by a workflow from a tag, and the artefacts are attached to
the GitHub release. There is no signing and no provenance attestation in 1.0.

## Outbound requests do not follow redirects

`urllib` carries every header except `Content-Length` and `Content-Type` to a
redirect target, **including one on a different host** — so a `302` from a
provider endpoint would hand it the `Authorization` or `x-goog-api-key` header.
Both HTTP transports therefore install a handler that refuses redirects rather
than following them; a redirect surfaces as the status it is. No completion API
or GitHub endpoint used here redirects in normal operation.

For the same reason, a provider reached over plain `http` must be on this
machine. `http://127.0.0.1:11434` is the documented local-Ollama case;
`http://gateway.example` is refused before anything is sent, because the prompt
and the key would otherwise cross a network in clear text.

## Denial of service

Partly bounded, and the honest statement is short.

`VERITAS_MAX_FILE_BYTES` is enforced **before** a file is read wherever the
source can answer its size from metadata — a working tree, which is the command
line and the dashboard. The git-backed provider used on a pull request cannot
answer without reading, so there the ceiling is still applied to what was read
([debt 54](progress.md#54-the-git-provider-cannot-answer-a-files-size-without-reading-it--unscheduled)).

`VERITAS_ANALYSIS_TIMEOUT_SECONDS` is read and not enforced
([debt 18](progress.md#18-analysis_timeout_seconds-is-still-unenforced--unscheduled)),
and the dashboard has no rate limit
([debt 57](progress.md#57-the-api-has-no-rate-limit-and-no-request-size-limit--the-deployments-job-not-enforced)).
Run analysis inside a job that has its own wall-clock limit — which a CI job
already does — and put a proxy in front of the dashboard.

Directory nesting is not a stack hazard: the walk is iterative, so a repository
cannot end an analysis with a `RecursionError` by nesting directories.

## Repository paths may not contain control characters

A path is rendered verbatim into terminal output, into a pull-request comment,
and into the field separator of a finding's fingerprint. POSIX permits every
byte but `/` and NUL in a filename, which makes a filename an injection vector
into all three: `\x1b[` starts a terminal control sequence that can erase the
findings printed above it, and `\x1f` is the separator
`stable_fingerprint` joins its parts with, so one path can be made to collide
with a different claim and displace its finding during deduplication.

`normalize_repo_path` rejects control characters outright. The file is reported
as unanalysable — a diagnostic a human reads — rather than carried into a report
under a name nobody can read unambiguously.
