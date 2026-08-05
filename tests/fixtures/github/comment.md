**V001-signature-mismatch** — verified broken · high

Parameter timeout of mypkg.client.Client.fetch was renamed to timeout_s.

- **Claim:** `client.fetch(url, timeout=30)`
- **Evidence:** documented `timeout=30`, actual `timeout_s=60` at `src/mypkg/client.py:88`
- **Reason:** `parameter_renamed: mypkg.client.Client.fetch.timeout` (`timeout` → `timeout_s`)

<!-- veritas:fingerprint:0670ae86646cb61d -->