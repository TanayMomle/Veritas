# Near misses

Every construct on this page looks like a claim and is not one. The snapshot for
this file is empty, and it must stay empty: each line here is a shape that a
looser rule would extract, and extracting any of them is the failure mode
`docs/adr/0001-deterministic-verification.md` exists to prevent.

## Words in backticks

Set it to `true` or `false`. Pass `--verbose` for more output, or `-q` to
silence it. The `timeout` is measured in seconds, and the `retries` count is
per host. A `widget` is the unit of work.

The default `timeout` is `30` seconds.

The default value is 30 seconds.

Timeouts default to thirty seconds.

The default `TIMEOUT` is `none`, and `RETRIES` defaults to `unset`.

## Files, versions and paths

See `README.md`, `pyproject.toml`, `setup.py`, `.github/workflows/ci.yml` and
`docs/adr/0001-deterministic-verification.md`. The current version is `0.1.0`
and the wheel is `widgets-0.1.0-py3-none-any.whl`.

Install with `pip install "widgets[parsing]"`.

## The standard library

Call `str.lower()` on the result, or `json.dumps(payload)` to serialise it.
`print(value)` writes to stdout, and `os.path.join(a, b)` builds a path.

```python
import json
import os.path

print(json.dumps({"a": 1}))
```

## Not Python

```bash
widgets fetch --timeout 30
```

```text
client.fetch(url, timeout=30)
```

```
client.fetch(url, timeout=30)
```

## An indented block

    client.fetch(url, timeout=30)

## A table with no subject

| Parameter | Default |
| --- | --- |
| `timeout` | `30` |

## Prose that mentions a default

The timeout defaults to 30 seconds unless the server says otherwise, in which
case retries defaults to whatever the header asked for.
