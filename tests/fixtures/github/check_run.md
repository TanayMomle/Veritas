2 documentation claims proven wrong

`acme/widgets@aaaaaaa..bbbbbbb` · 1.00s

| | |
| --- | ---: |
| files scanned | 12 |
| files skipped | 1 |
| parse failures | 1 |
| symbols indexed | 84 |
| documents scanned | 19 |
| claims extracted | 37 |
| verified broken | 2 |
| likely stale | 0 |
| unverifiable | 0 |
| verified consistent | 0 |

**Coverage was reduced: 2 diagnostics.** Anything they name was not checked, which is not the same as being correct.

## Findings outside this diff

These are about files the pull request did not change, so they could not be commented on inline.

### `README.md:7`

**V005-constant-mismatch** — verified broken · medium

mypkg.client.TIMEOUT is bound to 60, not 30.

- **Claim:** `The default timeout is 30 seconds.`
- **Evidence:** documented `30`, actual `60` at `src/mypkg/client.py:3`

<!-- veritas:fingerprint:520a0eacbee8f52d -->

## Coverage gaps

- `src/mypkg/broken.py:4` **parse_failed** — File contains a syntax error and was not indexed
- `aaaaaaa` **base_revision_degraded** — The base revision was indexed with 1 diagnostic; changes explaining a finding may be missing
