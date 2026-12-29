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

At `ff48b293` teach both declarations using their parameter lists
alone and the result is `unexplained_word` for each. The name of
the function is outside those fields. Next, let the graph learn
when a varying word identifies the enclosing record. Check that
it selects the right list when two are otherwise interchangeable.
Repeat with two receiver functions at different sites and with
records that have no programming language. Preserve the original
test of both complete-declaration lessons.
