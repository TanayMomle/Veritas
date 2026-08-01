# ADR 0003 — The core install has zero runtime dependencies

- **Status:** Accepted
- **Date:** 2026-08-01

## Context

`sentence-transformers` pulls PyTorch: roughly 2 GB of wheels and a multi-minute
install. Under [ADR 0001](0001-deterministic-verification.md) it contributes
nothing to a `VERIFIED_BROKEN` verdict — it only links prose to symbols, and its
strongest output is advisory.

Veritas is meant to run in a CI job, and eventually in a pre-commit hook. A tool
that downloads a deep-learning stack to check whether a README mentions a
renamed parameter will not be adopted for either.

The same argument applies more broadly. If the domain core imports FastAPI for a
settings object, or `pydantic` for validation, then every consumer of the core
inherits a web framework.

## Decision

The base install declares **no runtime dependencies at all**. Everything is an
extra:

| Extra | Pulls | Needed for |
| --- | --- | --- |
| `parsing` | tree-sitter, tree-sitter-python | Building symbol tables |
| `service` | FastAPI, uvicorn, SQLAlchemy, pydantic | Dashboard API and persistence |
| `llm` | anthropic | Suggested fixes |
| `embeddings` | sentence-transformers | Heuristic prose linking |
| `dev` | pytest, mypy, ruff, pre-commit | Development |

Two consequences are load-bearing:

1. **Settings use the standard library, not `pydantic-settings`.**
   `pydantic-settings` is the idiomatic choice and would be the right one in an
   application. Here it would make `pydantic` a hard dependency of the domain
   core, for roughly a dozen settings. `veritas/shared/config.py` is a typed env
   loader with explicit errors that name the offending variable.

2. **Optional features degrade, they do not crash.** `VERITAS_EMBEDDINGS_ENABLED`
   and `VERITAS_REMEDIATION_ENABLED` default to `false`. Enabling a feature
   whose extra is absent must fail at startup with a message naming the extra —
   never mid-analysis with an `ImportError`.

CI enforces this with a dedicated job (`core-is-dependency-free`) that installs
the package with no extras, imports the core, and fails if torch, tree-sitter,
FastAPI, SQLAlchemy or anthropic appear in the environment. A stray import in
`veritas.core` would otherwise be invisible in a dev environment where every
extra is installed.

## Consequences

**Good**

- `pip install veritas` is fast enough for a CI job or a git hook.
- The layering rule gets a second, cruder enforcement mechanism: a core module
  cannot import something the core install does not have.
- Deployments choose their own weight — a webhook worker needs `parsing` and
  `service`, a pre-commit hook needs only `parsing`.

**Bad**

- A hand-written config loader is code we own rather than code we import. The
  cost is bounded (about 100 lines, fully tested); the alternative was unbounded
  dependency reach into the core.
- Extras are a documentation burden: an error message that names the missing
  extra is now a requirement, not a nicety.

## Related

- [ADR 0001 — Deterministic verification](0001-deterministic-verification.md)
- Enforcement: `.github/workflows/ci.yml`, `src/veritas/shared/config.py`
