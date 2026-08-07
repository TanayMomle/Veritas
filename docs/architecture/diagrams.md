# Diagrams

One canonical picture of Veritas, and an index of the others. Every diagram in
this repository is drawn from the same source of truth — the code, and the
architecture tests that hold it in shape — so where a diagram and the code
disagree, the code is right and the diagram is a defect.

## The pipeline, end to end

From a repository to a patch a human reviews. This is the canonical diagram:
it is the one to read first, the one to update when the shape changes, and the
one the README links to.

![The Veritas pipeline: a repository is read, parsed into symbol tables and extracted into claims, verified by deterministic rules into findings, rendered by three surfaces, and — optionally, downstream of everything — turned into a drafted patch that a human reviews.](pipeline.svg)

Vector, and hand-written rather than exported: an SVG in a pull request produces
a diff a reviewer can read, and a PNG produces a binary somebody has to trust.
The source is [`pipeline.svg`](pipeline.svg).

Three things it is drawn to make unmissable:

1. **The model is downstream of every decision.** It appears in the third band,
   after a verdict already exists, and there is no arrow from it back into the
   analysis. It cannot make a finding, unmake one, or change what one says.
2. **The two lanes converge before anything is decided.** Code becomes a symbol
   table and a change set; documentation becomes claims. Neither lane decides
   truth — that happens once, in the rules, with both in front of it.
3. **Abstention is an output.** `UNVERIFIABLE` sits beside the other three
   verdicts rather than being an absence in the report.

## Layers

Which package may import which, and the rule that is enforced by a test rather
than by intention:

```
┌─────────────────────────────────────────────────────────────┐
│  cli            api                                         │  entry points
├─────────────────────────────────────────────────────────────┤
│  adapters       tree-sitter · git · GitHub · SQLite · LLM   │  infrastructure
├─────────────────────────────────────────────────────────────┤
│  analysis       code · docs · linking · verification · fix  │  the engine
├─────────────────────────────────────────────────────────────┤
│  core           models · ports                              │  domain
├─────────────────────────────────────────────────────────────┤
│  shared         config · logging · errors · text · paths    │  leaf kernel
└─────────────────────────────────────────────────────────────┘
```

Dependencies point downward only. The table of what each layer may import, and
the reasoning, are in [the architecture overview](overview.md#layers);
[`tests/test_architecture.py`](../../tests/test_architecture.py) parses every
module and fails the build on a violation.

## The others, and where they live

Each stays with the document that explains it, because a diagram read away from
its argument is a diagram that gets misread:

| Diagram | Where | What it answers |
| --- | --- | --- |
| Stage-by-stage pipeline (Mermaid) | [overview](overview.md#pipeline) | What each stage consumes and produces |
| Deployment topologies | [deployment](../deployment.md) | Which processes exist in each of the four ways to run Veritas |
| Trust boundaries | [security](../security.md#trust-boundaries) | What is untrusted, what is operator-supplied, and where they meet |
| Component sketch | [README](../../README.md#architecture) | The thirty-second version |
