# Examples

A repository whose documentation goes stale, and the workflows that catch it.

Every command below was run against the files in this directory, and every block
of output is what it printed — not an illustration of what it might.

## The demo repository

Two snapshots of the same small project:

```
examples/demo/
  before/    the code and the guide agree
  after/     two edits landed; docs/guide.md was never updated
```

The edits between them are ordinary and small — the kind that ship on a Friday:

| Before | After |
| --- | --- |
| `DEFAULT_TIMEOUT = 30` | `DEFAULT_TIMEOUT = 60` |
| `fetch(self, sku, timeout=…)` | `fetch(self, sku, timeout_s=…)` |

The **docstrings in `client.py` were updated with the code.** `docs/guide.md`
was not. That asymmetry is the whole product: a linter sees a documented
function and stops; Veritas sees a guide asserting a parameter that no longer
exists.

## Walkthrough

### 1. Before — nothing to report

```bash
veritas analyze examples/demo/before
```

```
Findings
  verified broken           0
  likely stale              0
  unverifiable              4
  verified consistent      20
  by severity           low 24

No documentation was proven wrong.

0 broken, 0 stale, 4 unverifiable, 20 consistent in 0.01s
```

Exit code `0`.

Read the counters, not the headline. **20 consistent** is the claim that "no
findings" is worth something: twenty assertions in the guide were checked
against the symbol table and held. **4 unverifiable** is the honest remainder —
four things that look like claims and cannot be decided, each with a reason
attached under `--verbose`. A tool that printed only "no issues found" would be
reporting the same thing whether it checked twenty claims or none.

### 2. After — three proven breaks

```bash
veritas analyze examples/demo/after
```

```
veritas 1.0.0  after@WORKTREE

Repository
  files scanned             1
  files skipped             0
  parse failures            0
  symbols indexed           8
  documents scanned         7
  claims extracted         24

Findings
  verified broken           3
  likely stale              0
  unverifiable              4
  verified consistent      17
  by severity           high 2, medium 1, low 21

docs/guide.md:10  V002-parameter-missing  inventory.client.InventoryClient.fetch declares no parameter named timeout.
  documented: timeout
  actual:     self, sku, timeout_s  src/inventory/client.py:29-39

docs/guide.md:20  V002-parameter-missing  inventory.client.InventoryClient.fetch declares no parameter named timeout.
  documented: timeout
  actual:     self, sku, timeout_s  src/inventory/client.py:29-39

docs/guide.md:13  V005-constant-mismatch  inventory.client.DEFAULT_TIMEOUT is bound to 60, not 30.
  documented: 30
  actual:     60  src/inventory/client.py:10

21 further findings were not shown; use --verbose

3 broken, 0 stale, 4 unverifiable, 17 consistent in 0.01s
```

Exit code `1`.

Three findings, two rules, and every field is a citation:

- **Line 10** — the code example calls `timeout=30`. The parameter is
  `timeout_s`, and the finding prints the real signature with the file and line
  it read it from.
- **Line 20** — the parameter table says the same thing in a different form, so
  it is reported separately. One claim, one finding: fixing the example does not
  silently fix the table.
- **Line 13** — the prose says the default is `30`; the literal in the source is
  `60`. Not a guess about what a sentence means: the value is bound to a name the
  sentence quotes.

Nothing here was inferred by a language model, and each line can be checked by
opening the file it names.

### 3. The abstentions

```bash
veritas analyze examples/demo/after --verbose
```

`--verbose` adds the seventeen consistent findings and the four unverifiable
ones. The unverifiable ones are the interesting half — for instance
`client.search matches no indexed symbol, and client is not a package this
repository declares`: the guide writes `client.search` where a reader knows
`client` is a local variable, and Veritas will not guess which symbol that is.

Guessing there is how a documentation checker earns its first false positive,
and a false positive costs more trust than a missed finding ever recovers.

### 4. A machine-readable report

```bash
veritas analyze examples/demo/after --format json --output report.json
```

The JSON document is the whole report — every finding, every diagnostic, no
filtering by verbosity. Progress and warnings go to standard error, so standard
output holds one parseable document.

### 5. Failing a build on it

```bash
veritas analyze examples/demo/after --fail-on broken
```

`broken` is the default and the only gating threshold there is. `LIKELY_STALE`
never blocks, and there is no severity gate — a policy that could suppress a
contradiction the symbol table proved is a policy that makes the exit code
meaningless.

## Example workflows

| File | What it does |
| --- | --- |
| [`workflows/ci-gate.yml`](workflows/ci-gate.yml) | Runs `veritas analyze` on every pull request and fails the job on a proven break |
| [`workflows/report-artifact.yml`](workflows/report-artifact.yml) | Runs without gating and uploads the JSON report — the way to start |

Both are complete files: copy one into `.github/workflows/` and commit it.

## What the demo cannot show

`examples/demo/` is two directories, not two commits, so `veritas analyze` reads
one revision and the two rules that need change evidence — a deleted symbol
(`V006`) and a broken example (`V008`) — abstain rather than conclude. The
`because:` line that names the edit responsible needs a base revision too.

All three appear where Veritas is meant to run: on a pull request, where the
checkout has both revisions. See
[the GitHub workflow](../docs/architecture/github-workflow.md), and
[debt 17](../docs/progress.md#17-the-cli-cannot-compare-two-revisions--partly-closed-in-phase-5)
for why the command line does not do it yet.

## Dashboard screenshots

Not included in this release. The analysis explorer needs a Node build and a
running API to photograph, and a screenshot that goes stale is the failure this
project exists to detect. What the six screens contain is described in
[the dashboard architecture](../docs/architecture/dashboard.md); to see it,
run it:

```bash
VERITAS_DATABASE_URL=sqlite:///./veritas.db veritas-api
```

```bash
cd web && npm install && npm run dev
```
