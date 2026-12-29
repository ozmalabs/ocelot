# Learning a condition inside a working file

30 December 2026. Start at `bf34d495`.

The SDK's latest Python test at `f2a1d561` adds a third layout
and compares the layouts that finish at a chosen file size with
a collection filtered by that limit. A reader has to know what
happens **at** the limit. Can the graph learn the condition from
examples, ask for a missing observation and insert it into code
it has helped to produce?

[Nopol](https://arxiv.org/abs/1811.04211) treats required truth
values at a condition as evidence for a repair. Here a developer
supplies those observations and identifies a site. A [study of
validation in repair agents](https://arxiv.org/abs/2607.28871)
checks whether the evidence distinguishes the original from the
proposal. The SDK parent already passed all 12 tests in this file.
We need to check which errors a new test would catch.

## Plan

```mermaid
flowchart LR
 A[Integer inputs and boolean answers] --> B[Fit comparisons in the graph]
 B --> C[Ask where consistent predicates disagree]
 C --> D[Save and resume with the answer]
 D --> E[Read the emitted expression back into the graph]
 E --> F[Check the labels and the original condition]
 G[Learn a test change from separate examples] --> H[Preview the test with a placeholder]
 H --> F
 F --> I[Replace one complete condition]
 I --> J[Check the file and run the test]
 J --> K[Compare omitted changes and deliberately wrong results]
```

1. Reuse the [selection learner](ocelot-conditional-functions.md),
   including its finite check of orderings and ties. Allow an
   instructor to request a boolean result with one to three named
   integer inputs and up to three explicit integer literals. Use one
   comparison or two joined by `and`. Keep boolean and integer labels
   distinct. Retain the current arithmetic and selection behaviour.
2. Allow a developer to identify a complete Python condition by its
   location. Preserve unrelated bytes. Check name availability,
   grouping, ambiguous sites, stale input, ties, conflicting examples,
   wrong types, disconnected rules and the result after a restart.
   Keep the file untouched when the original already satisfies the
   observations or the candidates still disagree.
3. In constructed tasks compare the inferred condition with an
   independent reference on inputs beyond the teaching points.
   Record questions and refusals as well as correct and wrong releases.
4. Try the SDK change in `conformance/suites/python/test_ozmapack_aligned_output.py`
   from `fbb6cf4b`. It is a guided case selected **after** reading
   the change. Keep supplied structure, literals, coordinates,
   examples and human choices visible. Check the generated file
   against the revision and run the test in a temporary copy.
   Repeat on the parent and on changed behaviour that a useful test
   would detect. Keep source execution outside the agent.

## Constructed checks

Freeze the inference code at `265d1582`. Select eight different
truth tables by digest for each combination of one to three
parameters and one or two comparisons. Exclude constant tasks
and any two-comparison behaviour that can be expressed with one.
Give the agent the argument names, literals −3 and 7, a placeholder
condition and four inputs including one true and one false case.
Check every draft and the final applied patch on the Cartesian
product of 15 integers, including both extremes of the input range
and at least three distinct values on each side of the literals
and in the interval between them.

Allow at most six additional labels. For each input start a second
agent with the same examples, then give it the same number of
extra labels from the same set of possible questions, in a fixed
digest order. Save and load between labels in both runs. Count
drafts separately from actual previews applied with Git. These
are tasks from the learner's own expression language.
