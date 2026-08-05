# GitHub workflow

Stage six, and the first one that is entirely outside the engine.

Everything here is an **outer adapter**. It receives a webhook, obtains two
revisions, calls `AnalysisPipeline`, and publishes what came back. It does not
verify documentation, extract a claim, compute a finding, compare two pieces of
text, or consult a language model — and that is enforced by
[`tests/test_architecture.py`](../../tests/test_architecture.py) rather than
promised here.

Rationale: [ADR 0008](../adr/0008-github-workflow-integration.md).

## The path a pull request takes

```mermaid
flowchart TD
    HOOK[webhook bytes] --> VERIFY{HMAC-SHA256<br/>over the raw body}
    VERIFY -->|invalid| REJ[Rejected]
    VERIFY -->|valid| ROUTE{event and action}
    ROUTE -->|draft, closed,<br/>label, other event| IGN[Ignored]
    ROUTE -->|opened, synchronize,<br/>reopened, ready_for_review,<br/>check_suite rerequested| TGT[PullRequestTarget]

    TGT --> START[check run: in_progress]
    TGT --> PROV[GitSourceProvider<br/>an existing checkout]
    PROV --> PIPE[AnalysisPipeline.run<br/>base_revision=base]
    PIPE --> OUT[AnalysisOutcome]
    PROV --> DIFF[changed_lines]

    OUT --> SPLIT{claim's line<br/>inside a hunk?}
    DIFF --> SPLIT
    SPLIT -->|yes| CMT[review comments]
    SPLIT -->|no| SUM[check run summary]
    CMT --> PUB[one review, one check run]
    SUM --> PUB
```

| Module | Responsibility |
| --- | --- |
| `github/webhook.py` | Verify, route, parse. Returns a decision, never raises for an ordinary delivery |
| `github/events.py` | `PullRequestTarget` and the three outcomes a delivery can have |
| `github/workflow.py` | The five steps above, in order |
| `github/review.py` | `Finding` → Markdown comment. Pure |
| `github/checks.py` | `AnalysisOutcome` → check run. Pure |
| `github/publisher.py` | Idempotent delivery |
| `github/client.py` | The five API calls, as a `Protocol`, with one `urllib` implementation |
| `git/commands.py` | The subprocess boundary — the only place Veritas runs another program |
| `git/provider.py` | `SourceProvider` over a git repository |

## Repository access

**Veritas reads a checkout. It never produces one.** Cloning, fetching and
authenticating belong to a CI checkout step or to the worker hosting the App —
they are the parts with credentials in them, and the parts no offline test can
exercise. Keeping them out means this adapter has no network failure mode for
source, and the whole workflow runs against a repository built in a temporary
directory.

`GitSourceProvider` uses git **plumbing** only, because porcelain output is
shaped by whatever is in a repository's own `.gitconfig`:

| Method | Command | Processes per analysis |
| --- | --- | --- |
| construction | `git rev-parse --show-toplevel` | 1 |
| `list_files` | `git ls-tree -r -z --name-only <rev>` | 3 — head, base, head again |
| `changed_lines` | `git diff --unified=0 --no-renames <base> <head>` | 1 |
| `changed_paths` | `git diff --name-only -z --no-renames <base> <head>` | 0 — the port's method; the workflow uses the more precise one |
| `read_text` | one long-lived `git cat-file --batch` | **1, for every blob at both revisions** |

**Six, and constant in the size of the repository** — ten files or ten thousand.
`list_files` is called three times because both stages enumerate: the indexer for
head and base, the document collector for head. Reading a file per `git show`
would instead be one process per file, and on a base-and-head pass over a real
repository process creation would dominate the run. `GitCatFile` holds one batch
process open and streams every blob through it, which is what
`test_the_cost_does_not_grow_with_the_repository` pins.

Two guards on that reader are worth naming. A revision is validated before it
reaches an argument vector, chiefly to refuse a leading `-` that git would read
as an option. And a path containing a newline is refused: the batch protocol is
one request per *line*, so a file named `notes\nHEAD:secrets.env` would otherwise
make the reader return a different object than the one it was asked for and
misalign every reply after it. The refusal becomes a `file_unreadable`
diagnostic for that one file — a visible gap rather than a silent substitution.

Four rules keep the boundary safe: no shell and a fixed argument vector;
revisions validated before they reach one, chiefly to refuse a leading `-` that
git would read as an option; `GIT_DIR` and its relatives stripped, so a run
inside a git hook cannot silently read the outer repository; and `-z` output, so
a newline in a filename cannot forge a record.

## What the pipeline gained

`AnalysisPipeline.run` takes an optional `base_revision`. With one, both
revisions are indexed and `SemanticDiffer` compares them, so `ChangeSet` and
`base_symbols` reach the `AnalysisContext` for the first time. Two consequences:

- `V006` and `V008` can reach a verdict. Both require change evidence
  ([ADR 0006](../adr/0006-verification-evidence-and-abstention.md) §1), and a
  full scan has none.
- Every other finding can carry the edit that caused it, which is the
  `because:` line in the terminal and the **Reason** line in a comment.

**Without one, nothing moved.** The full scan is the same code path it was, down
to the byte — the CLI's two snapshots are unchanged, and
`tests/unit/analysis/test_pipeline_incremental.py` states why.

**The base revision's own diagnostics are neither merged nor discarded.** A file
that failed to parse at base does not reduce coverage of the answer — verdicts
rest on the head table — so listing it beside the head diagnostics would send a
reader to a file that is fine now. What those failures are evidence *of* is that
the comparison saw less than the whole base revision, and a change may therefore
be missing from a finding's explanation. That is reported once per run as
`BASE_REVISION_DEGRADED`.

## What a comment says

Four fields, every one read off a `Finding`:

```markdown
**V001-signature-mismatch** — verified broken · high

Parameter timeout of mypkg.client.Client.fetch was renamed to timeout_s.

- **Claim:** `client.fetch(url, timeout=30)`
- **Evidence:** documented `timeout=30`, actual `timeout_s=60` at `src/mypkg/client.py:88`
- **Reason:** `parameter_renamed: mypkg.client.Client.fetch.timeout` (`timeout` → `timeout_s`)

<!-- veritas:fingerprint:0670ae86646cb61d -->
```

`Claim` is `Claim.raw_text` — the documentation verbatim, because that is the
sentence the author has to edit. `Evidence` is the citation. `Reason` is the
`SemanticChange` the diff recorded, and it is absent when there is none. There is
no fifth field and no branch in which Veritas writes prose of its own.

Documentation is arbitrary text about to be rendered on a public page, so every
interpolated value goes inside a code span whose fence is grown past the longest
backtick run in the content.

## Idempotency, and the one thing that is never touched

The trailing marker is the whole mechanism.

**Only comments carrying it are ever created, updated or suppressed.** A comment
without one was written by a person, and it is dropped before any decision is
made — so "never edit a human's comment" is a property of the code path, not
something to remember. Authorship is decided by the marker rather than by the
author login, because an App's token and a user's token can both post under an
account and the login changes when the credential does.

`Finding.fingerprint` excludes line numbers, so a rebase, a force-push or an
unrelated edit above the line produces the same identity. A finding already
present with the same body is left alone; one whose explanation changed is edited
in place; only genuinely new findings are posted, and they arrive as **one**
review, because a review is one notification and thirty calls are thirty.

## The review surface, and its honest limit

GitHub accepts an inline review comment only on a line **inside a hunk**, and
rejecting one comment rejects the **whole review**. So the bound is per line, not
per file:

- some line of the claim is inside a hunk → a review comment, placed on the first
  such line rather than on the claim's first line, which is frequently just
  outside the edit that broke it;
- no line of the claim is → the check-run summary, listed in full.

File-level bounding looks sufficient and is not. A stale sentence on line 5 of a
guide whose line 100 was edited is in a changed *file* and not a changed *hunk*;
posting there returns 422 and loses every other comment in the review with it.
That is what `changed_lines` exists for.

**The common case still gets a summary, not a comment.** Veritas exists for *code
changed, documentation elsewhere became stale* — and that documentation is, by
definition, outside the diff. Nothing is lost, but the thing a reviewer reads
first is a comment, and the case the product is named for does not get one.
Recorded as debt rather than worked around.

Where the provider cannot describe the diff at all, everything goes to the
summary rather than being posted blind.

## The conclusion

Read off `AnalysisReport.broken`, and nothing else:

| Result | Conclusion |
| --- | --- |
| A claim was proven wrong | `failure` |
| Nothing was proven wrong | `success` |
| Reporting without gating | `neutral` |
| The analysis did not finish | `cancelled` |

Identical to the exit-code policy in `veritas.cli.exits`, and pinned by a test
that runs both over the same reports. No severity gate, and `LIKELY_STALE` never
blocks — a severity gate would let policy turn a proven contradiction into a
warning by editing one map.

`cancelled` rather than `failure` for a crash is deliberate. "I could not read
the repository" and "your documentation is wrong" have different owners and
different fixes, which is the same distinction the exit codes make.

A review is always posted as `COMMENT`, never `REQUEST_CHANGES`. The check run is
the gate.

## What is deliberately absent

- **An HTTP server.** The receiver takes headers and bytes and returns a
  decision. Choosing a framework belongs to the phase that serves an endpoint.
- **App JWT minting.** Signing a JWT needs an RSA key and a cryptography library,
  and the installation-token exchange cannot be exercised offline.
  `TokenProvider` is the seam; `StaticTokenProvider` is what a CI job has.
- **Any new dependency.** `urllib.request`, `hmac`, `json`, `subprocess`.
- **Persistence.** `ReportStore` still has no implementation, and this phase
  produced no consumer that needs one.

## Further reading

- [Architecture overview](overview.md) — the layers and the pipeline
- [Verification](verification.md) — what a finding means before it is rendered
- [ADR 0008](../adr/0008-github-workflow-integration.md) — why each of these
  choices was made, and what each one costs
