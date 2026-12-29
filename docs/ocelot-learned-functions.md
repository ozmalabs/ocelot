# When can an earlier program help Ocelot write the next one?

29 December 2026. Starting commit `a5d7e0de`. The
[working edit study](ocelot-native-learning.md) asks whether Ocelot can
infer what to copy, preserve or move. This experiment asks whether the
agent can extend the set of operations it can use in a later search.

[DreamCoder](https://arxiv.org/abs/2006.08381) grows a language of
composable abstractions. [Stitch](https://arxiv.org/abs/2211.16605)
looks for useful abstractions in a corpus of programs. The 2026
[SkillForge preprint](https://arxiv.org/abs/2608.29841) connects reuse
with verification. We can test one part of this idea in Ocelot with
the existing [derived operator support](research/program_synthesis/DERIVED_OPERATOR_TIER_SLICE1_RESULTS.md).
That earlier study reported unchanged battery results because the
tasks supplied no derived operators.

## Experiment

`SynthEnumerate` already supports a temporary operator vocabulary.
Let the graph build that vocabulary from its own previous solutions.
The pilot gave the engine an expression for `1 + x*x` as a reusable
operator. It then found its square within 1,797 candidates. Without
that operator the same search exhausted 8,000. The pilot wired the
two calls by hand. Keep it in development.

```mermaid
flowchart LR
  A[Observe input and output pairs] --> B[Propose an expression]
  B --> C[Obtain new labels separately]
  C --> D[Search again with the larger specification]
  D -->|Changed| E[Retain revision and ask for new evidence]
  E --> C
  D -->|Conflict| F[Withhold and stop reusing]
  D -->|Same expression| G[Make eligible operations available]
  G --> H[Save and restart]
  H --> I[Learn a new function with different arguments]
  H --> J[Repeat without access to the earlier solution]
  I --> K[Check emitted code on independent inputs]
  J --> K
```

* One to three integer arguments. Begin with addition, subtraction,
  multiplication, minimum and maximum. Limit every search to five
  expression nodes and 8,000 candidates. Charge for the examples and
  searches that supplied each prior function separately.
* Hold back new labels until a first program exists. Repeat the search
  on all observations. Only an unchanged expression on additional
  distinct inputs can supply a new operator. A changed answer requires
  further evidence. Repetition cannot exclude another solution that
  agrees on the observed inputs.
* Native operator templates can contain the arithmetic primitives.
  A call to a learned helper is valid in a new solution. The engine
  cannot read a call inside a registry template. Keep this limitation
  explicit. Record offered and used operations separately.
* Compare a fresh world, one with the earlier expression, and one
  with an unrelated expression. Use the same budget for the new
  request. Check conflicting labels and changes to the earlier task.
  Try code with new parameter names. Execute only the controlled
  test programs in an independent harness.
* Test multiple families, including new tasks unrelated to the library.
  Count lost solutions as well as gains. Keep these constructed tests
  separate from repository results. No measured programmer time or
  autonomous ticket completion follows from this trial.
