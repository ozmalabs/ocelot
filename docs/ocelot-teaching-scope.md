# Can words locate the scope of a demonstration?

30 December 2026. Start at `874826c8`.

An instructor can [teach a new expression](ocelot-learning-instructions.md)
using a grammar selector, but must understand how the parser groups
fields. The [automatic selector](ocelot-choose-a-unit.md) looks for
a similar occurrence in the file. A short, self-contained example
often has only a single occurrence.

[REFAZER](https://arxiv.org/abs/1608.09000) studies how to rank
different abstractions of an observed change.
[Agentic Generation of AST Transformation Rules for Fixing Breaking Updates](https://arxiv.org/abs/2606.24446)
measures reuse on other clients as well as successful compilation.
Here the alternative abstractions are views of a single change.
Use the words in the demonstration to tell which fields the learner
should be able to see. Judge the choice on subsequent requests.

## Plan

```mermaid
flowchart LR
 A[Show an edit with a description] --> B[Locate every range explaining the change]
 B --> C[Observe different depths of each range]
 C --> D[Count words naming inputs and new fields]
 D --> E[Choose a supported view or request a scope]
 E --> F[Learn from the second demonstration]
 F --> G[Try new words after a restart]
 G --> H[Compare patches and unchanged controls]
```

* Keep the earlier behaviour with no description. Expose the same
  syntax views available by explicit name. Reuse the existing rules
  for evidence, instruction learning, site choice and replay.
* Count a view only when it contains the edit, exposes evidence
  about both the input and the requested result, and leaves other
  occurrences aligned. Require a choice between genuinely different
  tied views. Check unrelated record kinds too.
* Compare the first lesson with `--unit auto` and a chosen selector
  on the same demonstrations. Load the saved lesson and supply
  the same new request in both arms. Include calls in Python,
  JavaScript and Rust, changes to lists with different lengths,
  and an expression in a guard. Withhold the expected file and
  test a repeated request and an unfamiliar instruction. Run the
  same comparison on the two previously inspected SDK and Studio
  changes. No fresh independent work is claimed here.
