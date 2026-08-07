# Benchmark results

Taken by `python -m tools.benchmark`. Methodology, and what these numbers
are and are not evidence for, is in [performance](../performance.md).

## Environment

| Field | Value |
| --- | --- |
| Veritas | 1.0.0 |
| Commit | `f36610c` |
| Python | CPython 3.13.2 |
| tree-sitter | 0.25.2 |
| Operating system | Windows 10.0.26200 |
| Machine | AMD64 |
| Processor | Intel64 Family 6 Model 154 Stepping 4, GenuineIntel |
| Logical CPUs | 12 |
| Taken at | 2026-08-07T17:08:46+00:00 |

## Results

Each workload was run 1 time(s) to warm the page cache, then
timed over the repetitions below. Peak heap is a separate `tracemalloc`
pass and is not included in the timings.

| Workload | Fastest | Median | Slowest | Peak heap | Files | Symbols | Claims | Findings |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `self-scan` | 1.409 s | 1.416 s | 1.449 s | 15.0 MiB | 329 | 5414 | 489 | 489 |
| `synthetic-50` | 0.183 s | 0.185 s | 0.189 s | 1.6 MiB | 51 | 401 | 550 | 550 |
| `synthetic-200` | 0.694 s | 0.705 s | 0.709 s | 6.5 MiB | 201 | 1601 | 2200 | 2200 |
| `synthetic-1000` | 3.621 s | 3.648 s | 3.717 s | 34.5 MiB | 1001 | 8001 | 11000 | 11000 |
| `git-scan` | 1.436 s | 1.478 s | 1.510 s | 14.3 MiB | 315 | 5203 | 398 | 398 |
| `revision-comparison` | 2.086 s | 2.127 s | 2.178 s | 23.2 MiB | 315 | 5203 | 398 | 398 |

## What each workload is

- **self-scan** (5 repetitions) - Full scan of the Veritas repository - real documentation, real symbol table.
- **synthetic-50** (5 repetitions) - Full scan of a generated repository of 50 modules and 50 documents.
- **synthetic-200** (5 repetitions) - Full scan of a generated repository of 200 modules and 200 documents.
- **synthetic-1000** (5 repetitions) - Full scan of a generated repository of 1000 modules and 1000 documents.
- **git-scan** (5 repetitions) - Full scan of f36610cd8a89 read through git rather than the filesystem - the control for the comparison below.
- **revision-comparison** (5 repetitions) - Comparison of d6716282549c with f36610cd8a89 - both revisions indexed (debt 29).
