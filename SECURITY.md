# Security policy

## Supported versions

| Version | Supported |
| --- | --- |
| 1.0.x | ✅ Fixes are released as 1.0.z |
| < 1.0 | ❌ Development versions; upgrade to 1.0 |

## Reporting a vulnerability

Report privately through
[GitHub's security advisory form](https://github.com/veritas-dev/veritas/security/advisories/new).
**Do not open a public issue**, and do not include a proof of concept in one.

Please include the version, the platform, what an attacker can do, and the
smallest input that reproduces it. A repository fixture that triggers the
behaviour is worth more than a description of it.

You should expect an acknowledgement within three working days and an assessment
within ten. If a fix is warranted it ships as a patch release with an advisory
that names the reporter, unless anonymity is requested.

## What is in scope

Veritas parses untrusted input by design — a repository, a webhook payload, a
model's answer — so anything that turns one of those into code execution, a file
read outside the repository, or a leaked credential is in scope:

- Escaping the repository root through a crafted path in a diff, a document or a
  git object.
- Executing repository content during analysis. Veritas never imports or runs
  the code it reads, and a defect that causes it to is a vulnerability.
- Forging a webhook: bypassing the HMAC verification in
  `veritas.adapters.github.webhook`.
- Leaking a token or an API key into a log, a report, a comment or an exception
  message.
- Exfiltrating repository content through the remediation prompt beyond what
  [the threat model](docs/security.md#what-leaves-the-machine) describes.
- SQL injection or database corruption through `veritas.adapters.storage`.

## What is not in scope

These are documented properties rather than defects. Argued in
[the threat model](docs/security.md) and in
[limitations](docs/limitations.md):

- **The dashboard has no authentication.** It binds `127.0.0.1` by default;
  exposing it to a network is an operator decision, and doing so without a
  proxy that authenticates is the operator's risk.
- **Veritas runs as whatever credential it is given.** It never mints an App
  JWT ([debt 26](docs/progress.md#26-the-app-cannot-authenticate-as-an-app--unscheduled)).
- **A remediation prompt is sent to the configured provider.** That is the
  feature; it is off by default, and what it sends is documented.
- Denial of service through a deliberately pathological repository. The only
  bound today is `VERITAS_MAX_FILE_BYTES`
  ([debt 18](docs/progress.md#18-analysis_timeout_seconds-is-still-unenforced--unscheduled)).
- Findings that are wrong. A false positive is a correctness bug — report it as
  an issue, with the fixture.
