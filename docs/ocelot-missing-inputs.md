# Using lessons to ask about a missing input

30 December 2026. Start at `2a9b8d82`. The [forwarding check](ocelot-instructed-insertions.md#historical-results)
exposed a specific problem. In 15 of the 18 files the agent could
recognise the operation and was blocked by the environment. Its
message said a name was locally bound. For most of those cases
the opposite was true. The operation required a local which
was absent.

[Action-Model Acquisition from Noisy Plan Traces](https://ijcai.org/proceedings/2013/359)
and [Learning Lifted Action Models from Unsupervised Visual Traces](https://arxiv.org/abs/2604.19043)
study how observations can constrain a model of what an action
needs and what it changes. Here the facts are compiler observations.
An instructor can show a name becoming available after one edit and
being used by another. Can the graph connect the two using the
roles of words it has learned, even if the new words have never
occurred together?

## Plan

```mermaid
flowchart LR
 A[Observe local names before and after demonstrations] --> B[Check what an instruction can introduce]
 C[New request] --> D[Identify an unmet need]
 D --> E[Would the missing input resolve this objection]
 E --> F[Compare current lessons in this agent]
 B --> F
 F --> G[Show possible instructions and unresolved words]
 G --> H[Preview a chosen instruction on the current file]
 H --> I[Check the original request again on the revised file]
```

1. Check both directions of a reservation failure. Report an
   absent name only if a hypothetical change to its availability
   would resolve the mismatch. Preserve protections against removing
   a local, capturing a reference or changing an excluded record.
2. Require evidence from every demonstration used to introduce a
   name. Match the kind of enclosing record. Keep alternatives
   visible and leave unsupported words open. Do not assume the
   instructor wants to add a parameter or that a candidate will
   fit this file. The normal lesson and parser must still check it.
3. Use the same rules for non-code records. Exercise live ownership,
   restart, amended evidence, missing rules and multiple candidate
   lessons. Measure the start and end of a two-step change and
   repeat the historical inputs as a diagnostic.

## Checking advice on the historical calls

In the [replay](../evaluation/repository_coding/prerequisite_checks.py)
of 18 closed cases, the graph identified a missing value in 15
files. There were 16 matching calls because one file had two
possible sites. Each question named the requested value.
The agent had two candidate declaration lessons, one from
[Ozagia](ocelot-instructed-insertions.md#ozagia) and one from
[the SDK](ocelot-learning-instructions.md#guided-lines-in-two-inspected-files).

* [Before checking](../evaluation/reports/ocelot_native_20261229/prerequisites-before.json),
  `b0c73068` offered both lessons at every one of those calls.
  Of the 32 suggestions, just one gave a preview when tried.
* [After checking](../evaluation/reports/ocelot_native_20261229/prerequisites-filtered.json),
  `ff48b293` kept all 16 questions and only that one suggestion.
  The adapter supplies the declaration at the compiler's position.
  The graph rechecks the opening, aligned end, named ranges, local
  bindings, exceptions and scope against current evidence.
* The diagnostic used `Any` for an open type. The remaining option
  added a parameter and made the second preview possible. This
  measures applicability. The human change used a more specific
  type. No points are added to the first history score.

## Learning which record a word names

At `ff48b293` two demonstrations of the parameter list alone
returned `unexplained_word`. The name of the function lay outside
the list. At `87020442` a changing word can identify the enclosing
record. The value must vary and match the same word position in
every example. Both observations must name the same owner.
The same rule picks a shelf in a particular store, a parameter list
in a particular function, or one of two calls in different functions.
A second eligible site in the same function still needs review.

For example, teach both of the following with
`--unit function_definition.parameters/default_parameter` in one
[described lesson](ocelot-learning-instructions.md).

| Instruction | Original parameters | Revised parameters |
| --- | --- | --- |
| `give sample keyword quality default None` | `(data)` | `(data, *, quality=None)` |
| `give count keyword trim default False` | `(catalog, label, size)` | `(catalog, label, size, *, trim=False)` |

With a separate lesson for [forwarding](ocelot-instructed-insertions.md),
ask `forward trace to service.process` in a function called `batch`.
If `trace` is absent the agent can show
`give batch keyword trace default <word 6>`. The default remains
a question. The JSON `suggestions` contain lesson IDs and arrays
of words. A `null` needs input. If a parameter is appropriate,
use [a combined preview](ocelot-dependent-edits.md#try-one-combined-preview)
with `--supply-edit 'give batch keyword trace default False'`.
For separate steps, request `--ask-edit 'give batch keyword trace default False'`
with the chosen lesson. Review the patch, apply it to a copy and repeat
the first request. The agent checks the changed source again.
It cannot decide whether a local assignment, module reference
or interface change is appropriate.

## Comparing two changes with the recorded edits

The narrower lessons use the lists above and a typed example that
also names the function. On each suggestion the evaluation supplied
`None` for an open default and `Any` for an open type. It compared
parameters inside the same chain of functions and classes. To
test the call separately it restored the original parameter list
and compared the **entire** syntax tree with the isolated call edit.

| Closed replay | Suggestions | Parameter previews | Follow-up previews | Call matches | Both match | Complete files |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Enclosing names](../evaluation/reports/ocelot_native_20261229/prerequisites-fields.json) | 11 | 11 | 9 | 8 | 2 | 0 |
| [Shared markers](../evaluation/reports/ocelot_native_20261229/prerequisites-markers.json) | 10 | 10 | 8 | 7 | 2 | 0 |

At `ab22c667` the graph remembers a named, single-field marker
that occurred exactly once in each example, even if its position
varied. That removed the proposal for a positional parameter when
every typed example included a keyword separator. An incidental
shared value can also narrow the lesson. Vary such values when
teaching. The earlier full-declaration check still gave one preview.

There were nine files with suggestions. Two sites in one file
received the same advice and needed a choice before the call
could be edited. The two matching pairs introduced `fmt=None`
and forwarded `fmt` to `resolve` in the same constructor.
**This is one distinct change.** Ozagia `aeaedf76` is a generated
copy of SDK `bae5705c`. Byte comparisons missed the generated
comment. Grouping the parent, isolated change and recorded file
by their syntax trees leaves 17 distinct triples across 18 files.
The registry edits and the new helper in this change are still
missing. The original independent results stand.

After [preparing the history](ocelot-instructed-insertions.md#historical-results)
run the following from the same environment.

```bash
python -m evaluation.repository_coding.prerequisite_checks "$out" "$out/whole.json"
python -m evaluation.repository_coding.prerequisite_checks --parameters "$out" "$out/fields.json"
```
