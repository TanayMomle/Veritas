# Golden corpus

The regression net for the verification engine, and the source of the precision
number Veritas claims. Populated from phase 1 onward; the contract is fixed now
so cases can be written as each rule lands.

## Shape

Each case is a directory containing two repository snapshots and the expected
answer:

```
tests/fixtures/corpus/
  parameter-renamed/
    before/            repository at the base revision
      src/client.py
      README.md
    after/             repository at the head revision
      src/client.py
      README.md
    expected.json      the findings the engine must produce
```

`expected.json`:

```json
{
  "description": "README documents a parameter that was renamed in the same PR.",
  "findings": [
    {
      "rule_id": "V001-signature-mismatch",
      "verdict": "verified_broken",
      "severity": "high",
      "claim": { "path": "README.md", "line": 12, "subject": "Client.fetch" },
      "evidence": [
        { "path": "src/client.py", "line": 88, "expected": "timeout", "actual": "timeout_s" }
      ]
    }
  ]
}
```

Findings are matched on `rule_id`, `verdict`, claim location and evidence
locations. Message wording is not asserted — prose should be improvable without
breaking the suite.

## The two case types

Both are required, and the second matters more.

**Positive cases** — documentation that genuinely became false. These measure
recall.

**Negative cases** — documentation that changed, or code that changed, without
the documentation becoming false. `expected.json` lists no findings. These
measure precision, and precision is the product
([ADR 0001](../../../docs/adr/0001-deterministic-verification.md)).

Every negative case should be a plausible near miss, not an easy one:

- A parameter renamed *and* the README updated in the same commit
- A private helper renamed while the public wrapper is unchanged
- A default changed in a function the documentation never mentions
- Two symbols named `fetch`, where the documented one did not change
- A docstring reworded with no semantic difference

A new rule ships with at least one positive case and one negative case that the
rule must *not* fire on.

## Writing a case

Keep snapshots minimal — the smallest repository that reproduces the situation.
A large fixture makes a failure expensive to diagnose and tempts the next
author to skip adding one.

Name the directory after the situation, not the rule: `parameter-renamed`,
`readme-updated-in-same-commit`, `ambiguous-symbol-reference`. Rules get
renumbered; situations do not.
