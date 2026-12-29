# Which condition produced these observations?

30 December 2026. Start at `3bd424d3`. The [predicate
learner](ocelot-guard-examples.md) takes a file position. If a
developer gives the current and intended results on the same
integer inputs, can the graph also find the site?

In a preliminary scan of five [repository snapshots](ocelot-call-history.md)
3,541 Python conditions fit the comparison grammar and naming
limits in files below 1 MiB. Of these, 1,378 shared their variable
names with another such condition in the file. This is a syntax
count. It includes untyped inputs and expressions that would not
be appropriate to change.

## Research and plan

[Nopol](https://arxiv.org/abs/1811.04211) uses passing and failing
tests and obtains expected branch values by intervention. Here the
teacher supplies the values. The agent never runs the source.
[Choose, Don't Label](https://arxiv.org/abs/2604.08792) uses
differences among candidate behaviours to elicit decisions.
We can show the remaining locations when several agree with
the observations. The [placebo comparison of fault
localisation](https://arxiv.org/abs/2609.00854) motivates separating
the value of localisation evidence from the advantage of restricting
the edit to a small region. Keep both simple baselines.

```mermaid
flowchart LR
 A[Read supported conditions and their inputs] --> B[Compare input names]
 C[Observe current results] --> D[Check every candidate in the graph]
 B --> D
 D --> E{One location fits}
 E -->|No| F[Show conflicts and withhold]
 E -->|Yes| G[Require both a failure and a preserved observation]
 H[Describe intended results] --> G
 G --> I[Learn the condition and ask about remaining disagreements]
 I --> J[Read the result back and check the file position]
 J --> K[Verify the patch on separate inputs]
```

1. Reuse the native expression reader, verifier, predicate search,
   questions and release check. The adapter exposes the observed
   expressions and renders the selected span. No positional guess
   or evaluation of the file in Python.
2. Require all named inputs, an exact file, a unique supported
   condition matching the observed outputs and evidence for the
   change. Keep observation and intent distinct across restart.
   Withhold on duplicates, missing evidence, contradictory
   behaviour or a competing site already matching the intended
   results. Support the original named return and manual location
   interfaces. Check scrambled observations and a removed rule.
3. Freeze the implementation and sampling before inspecting cases.
   Preserve the initial results. No benchmark number constitutes a
   reason to relax a check.

## Comparison before sampling

Use Git blobs at the pinned tips of Ozagia, Ozma, OzmaOS, Studio
and the SDK. Read ordinary UTF-8 Python source up to 256 KiB.
Consider complete conditions of the form `name op integer`, with
the literal on either side. Require at least one other supported
condition with the same set of names in this file. Use only the
six integer comparisons. Change a strict comparison to inclusive or
vice versa, or exchange equality and inequality. The teacher
identifies the input and literal. Give observed and desired results
at the boundary, one below and one above. No location, replacement,
recorded file or unchanged answer is given to the agent.

Select up to 12 distinct blobs per project in digest order and
one task per blob. Skip repeated blobs across projects. Save all
requests before grading. The baseline methods choose the first
eligible position with those names, or require unique names. Score
their location guesses independently from the solver. Compare
with giving the exact location to the predicate learner. Preserve
unanswered questions and multiple matches as separate outcomes.
Use an already corrected file and a duplicate of the observed
condition as controls.

Apply each patch independently and require the intended location,
unchanged surrounding bytes and the original truth table on held
integers. Execute only the isolated, restricted comparison over
integers. These are introduced errors at actual source locations.
The test assumes that inputs are integers, that the intended
condition uses the named inputs and that the developer can observe
its output. It cannot show that a fault in a running project can
be diagnosed from an issue or a failing test alone.
