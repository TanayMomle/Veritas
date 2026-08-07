# Performance

Veritas' debt register has said *measure first* since phase 2. This page is the
measurement, and it is the first one this project has.

Two things it is not. It is **not a promise**: every number here was taken on one
machine on one day, and the machine is named so you can discount it. And it is
**not a tuning pass**: nothing in the product was changed because of a number
below. The value of a measurement is that the next person to propose an
optimisation has to argue against it.

## Method

`python -m tools.benchmark` — the harness lives in
[`tools/benchmark/`](../tools/benchmark/), outside the product tree, and ships in
the sdist but not the wheel.

```bash
.venv/Scripts/python -m tools.benchmark --output .benchmarks
```

| Decision | What it is | Why |
| --- | --- | --- |
| Warm-up | 1 discarded run per workload | Excludes the cold page cache, which is not what is being measured |
| Repetitions | 5 timed runs kept | Enough for a median; small enough that the suite finishes |
| Statistics | fastest, median, slowest | The fastest run is the least noise-contaminated estimate of the *work*; the median is what a caller waits for; the slowest is not discarded, because a hidden worst case is how benchmarks mislead |
| Percentiles | none | A p95 estimated from five samples is arithmetic dressed as a percentile |
| Memory | a separate `tracemalloc` pass | `tracemalloc` hooks every allocation, so a run under it is not the run that was timed |
| Counters | reported beside every timing | "1.4 seconds" is unreadable without "over 327 files, 5,398 symbols and 431 claims" — the same argument the CLI makes for printing coverage before findings |
| Environment | captured automatically | Python, tree-sitter, OS, CPU, commit and timestamp travel with every result |

Five workloads, chosen so that no single number carries an argument on its own:

| Workload | What it is evidence about |
| --- | --- |
| `self-scan` | A real repository's own documentation, read from the filesystem |
| `synthetic-50` / `-200` / `-1000` | How cost **grows** with the number of modules. Generated deterministically — same arguments, same bytes ([`corpora.py`](../tools/benchmark/corpora.py)) |
| `git-scan` | One revision read through `git cat-file` instead of the filesystem. The **control** |
| `revision-comparison` | Two revisions, both indexed — what a pull request actually pays ([debt 29](progress.md#29-a-pull-request-indexes-the-whole-repository-twice--unscheduled)) |

The last two are a pair, and that is the point. Timed alone, a comparison's cost
mixes two changes — a second index, and a different way of reading bytes — and
the difference gets attributed to whichever one the reader already believed in.

## Results

Full output, regenerated rather than transcribed:
[`docs/benchmarks/README.md`](benchmarks/README.md), with the machine-readable
run beside it.

**Machine:** Windows 11 (10.0.26200), Intel Core i7-1255U class (12 logical
CPUs), CPython 3.13.2, tree-sitter 0.25.2, Veritas 1.0.0 at `f36610c`,
2026-08-07.

| Workload | Fastest | Median | Slowest | Peak heap | Files | Symbols | Claims |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `self-scan` | 1.409 s | 1.416 s | 1.449 s | 15.0 MiB | 329 | 5,414 | 489 |
| `synthetic-50` | 0.183 s | 0.185 s | 0.189 s | 1.6 MiB | 51 | 401 | 550 |
| `synthetic-200` | 0.694 s | 0.705 s | 0.709 s | 6.5 MiB | 201 | 1,601 | 2,200 |
| `synthetic-1000` | 3.621 s | 3.648 s | 3.717 s | 34.5 MiB | 1,001 | 8,001 | 11,000 |
| `git-scan` | 1.436 s | 1.478 s | 1.510 s | 14.3 MiB | 315 | 5,203 | 398 |
| `revision-comparison` | 2.086 s | 2.127 s | 2.178 s | 23.2 MiB | 315 | 5,203 | 398 |

### What the numbers say

**Cost is close to linear in the number of files.** 50 → 200 → 1000 modules
costs 0.183 s → 0.694 s → 3.621 s: 3.8× and 5.2× for 4× and 5× the files. Per
module the synthetic corpus costs 3.5–3.6 ms at every size and holds ~35 KiB of
peak heap. There is no size at which the cost bends upward in the range
measured.

**A comparison costs 1.45×, not 2×.** This is the controlled pair: `git-scan`
and `revision-comparison` read the same commit through the same provider, and
differ in one thing — the base pass. 1.436 s → 2.086 s is +0.65 s, against a
whole head pass of 1.44 s. Debt 29 says a pull request "indexes the whole
repository twice", and it does — but the base pass **indexes only**. It collects
no documents, extracts no claims and verifies nothing, so it costs less than
half of a head pass. Memory says the same: 23.2 MiB against 14.3 MiB, which is
the second symbol table and nothing else.

**Reading blobs through git costs little, and this is not a controlled
measurement.** `git-scan` (1.436 s over 315 files) against `self-scan` (1.409 s
over 329 files) is a few percent apart, but the two read different file sets —
`git-scan` reads a commit, `self-scan` reads the working tree, which here held
uncommitted files. Read it as *bounding* the cost of `cat-file --batch`
streaming at a few percent rather than as proving it zero. Phase 5's claim — one
long-lived git process instead of one per file — survives the measurement; it
has not been isolated by it.

**Nothing here justifies an optimisation.** A 1.4-second full scan of a
327-file repository and a 2.1-second pull-request comparison are both far inside
any CI budget. Debt 29's own note stands: the obvious fix — bounding the index
by the changed files — is *wrong*, because a claim about an untouched file still
needs that file's symbol. The measurement says the thing that would be
dangerous to get wrong is also not worth doing.

**Claims outnumber symbols in the synthetic corpus**, and by design: 11 claims
per module against 8 symbols. That makes the generated numbers an upper bound on
extraction cost relative to a real repository, where the ratio is the other way
round (5,414 symbols to 489 claims in `self-scan`). Read the synthetic rows as
*scaling*, and the self-scan row as *cost*.

### What the numbers do not say

**Between-invocation variance is larger than within-invocation spread.** The
first invocation on this machine recorded 6.13 s for `revision-comparison`;
the three after it recorded 2.08 s, 2.15 s and 2.09 s, with a within-run spread
of under 0.1 s each. One discarded warm-up removes a cold page cache *inside* an
invocation, and does not remove a cold git object cache across one. Treat the
min/median/slowest columns as the spread of a warm process, not as a confidence
interval for a first run on a cold machine.

**One machine, one operating system.** No Linux number, no macOS number, and no
CI number. Windows Defender scans files as they are read, which is a real cost
that a Linux runner does not pay.

**No 10,000-file measurement.** The largest workload is 1,000 modules. Linearity
up to 1,000 is evidence for 2,000, not for 100,000.

**Nothing about the dashboard or the model providers.** Query latency over a
large stored analysis ([debt 35](progress.md#35-findings-are-filtered-in-python-over-one-loaded-analysis--unscheduled))
and provider latency, cost and answer quality
([debt 46](progress.md#46-provider-behaviour-is-unmeasured--unscheduled)) are
both unmeasured. Remediation is off by default and unwired, so neither is on any
path a user runs today.

## If a scan is slow

In the order worth trying:

1. **`--include`** narrows the analysis to a subtree. Cost is linear in files,
   so half the files is half the time.
2. **`VERITAS_MAX_FILE_BYTES`** (default 1 MiB) skips generated and vendored
   files, which are the usual cause of an unexpectedly large symbol table. What
   was skipped is reported as a diagnostic, never silently.
3. **Run it in a job with a wall-clock limit.** `VERITAS_ANALYSIS_TIMEOUT_SECONDS`
   is read and not enforced in-process
   ([debt 18](progress.md#18-analysis_timeout_seconds-is-still-unenforced--unscheduled)),
   so the bound has to come from outside.

## Proposing a performance change

Bring a before and an after from the same machine, taken with the same harness,
and say which workload moved. A change that improves `synthetic-1000` and leaves
`self-scan` alone is a change to something real repositories do not do.

The known allocation-heavy paths named in
[debt 7](progress.md#7-no-performance-measurement--closed-in-phase-8) — source
encoded to UTF-8 twice per file, body hashing decoding leaf tokens individually
— are still there. They are now measured rather than suspected, and the
measurement does not make either of them urgent.
