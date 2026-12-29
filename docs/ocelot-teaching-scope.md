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

## Using the selector

On the first demonstration use `--unit auto` with `--learn-edits` and
`--describe-edit`. See [the full command sequence](ocelot-learning-instructions.md).
The second demonstration loads that session and names the lesson.
There is no need to repeat the selector. The first observation
selects the scope. The second still has to justify the meaning and
direction of the instruction.

The graph asks for ranges accounting for the whole edit. For
each occurrence the adapter exposes the available grammar fields,
nested child paths and terminal tokens. The graph requires a word
referring to the original or its stable enclosing name and a word
appearing in the new part but absent from the original fields.
Among qualifying views it prefers the most distinct words, then
the narrowest original span. It tries to keep unmentioned subtrees
intact. Ties with different records or different boundaries require
a choice. The JSON `selection` shows the unit, count of visible
words and equivalent names.

For `send(user)` becoming `post(user)` the selected view is `call`.
Here the argument list stays whole. With another demonstration
the agent can learn to change `add(items[index], size)` to
`emit(items[index], size)`. A lesson changing a keyword inside
the list needs a deeper view.

A literal match can be coincidental. Auto selection uses only
the first edit and can choose a scope that a later demonstration
contradicts. Start a new lesson with an explicit unit if that
happens. The comparison is bounded to a single edited occurrence,
up to 128 source fields on each side of the proposed range,
32 child levels and 1,024 candidate readings. If the words lack
a cue on either side, supply the unit yourself.

## Results

[Before](../evaluation/reports/ocelot_native_20261229/instruction-scope-before.json)
the graph declined all eight first demonstrations. With an explicit
unit, all eight produced the intended edit after two demonstrations.
[After](../evaluation/reports/ocelot_native_20261229/instruction-scope.json)
both methods produced all eight exact previews. Neither changed any
of the 16 controls. These are small constructed exercises.

On the [closed file replay](../evaluation/reports/ocelot_native_20261229/taught-auto.json)
both target lines still matched, with no manual locations or grammar
names. For SDK `9ad77016` the graph chose `parameters/default_parameter`.
For Studio `ad76155c` it chose `parenthesized_expression/*`. Neither
changed either control. Both files still need other edits. The
improvement is in the amount of instruction required.

From the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises)
run the following.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.instructed_units "$out/choices.json"
python -m evaluation.repository_coding.taught_words --auto .. "$out/real.json"
```
