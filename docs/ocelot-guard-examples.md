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

## Results

The [48 tasks](../evaluation/reports/ocelot_native_20261229/guard-examples.json)
used 190 additional labels per method. Four initial labels alone
produced 11 correct drafts and **one** agreed patch. A correct draft
may coincide with the answer while other possible functions would
disagree on new inputs. A preview requires agreement.

| Additional labels | Correct drafts | Correct patches | Wrong patches | Withheld |
| --- | ---: | ---: | ---: | ---: |
| Inputs selected by the graph | 46 | 39 | 0 | 9 |
| Same budget per case, fixed order | 25 | 7 | 0 | 41 |

All seven tasks solved in fixed order were also solved with questions.
Asking solved all 16 tasks on one parameter, all 16 on two and seven
of 16 on three. For three parameters it took 92 more labels and
still left nine open. These results measure active learning with
correct answers and a known set of possible conditions. They say
little about discovering a condition outside that set, choosing a
location or understanding an issue report.

## Cost of choosing a question

A comparison can only distinguish order and ties. Between two
consecutive literals the graph now retains the first tuple for
each possible order, including equal inputs. It preserves the
earliest witness when several questions have equal value. Arithmetic
still needs actual magnitudes and keeps its full set of probes.

We timed one call to `learn_function` in a new world on a shared
machine, five times per revision, alternating which revision ran
first in each pair. The [measurements](../evaluation/reports/ocelot_native_20261229/guard-cost.json)
include CPU time, wall time, run order and the question returned.
Rerun the same [script](../evaluation/repository_coding/guard_cost.py)
from each checkout using `python - < /path/to/guard_cost.py` with
that checkout on the Python path.

| Parameters | Literals | Probes before → after | Median wall seconds at `1733b876` | At `eb615645` |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 0 | 27 → 13 | 0.0325 | 0.0319 |
| 2 | 2 | 64 → 31 | 0.0229 | 0.0176 |
| 3 | 2 | 1,331 → 233 | 5.6994 | 0.2333 |
| 3 | 3 | 3,374 → 535 | 53.9433 | 1.4711 |

Each pair selected the same inputs and counted the same behaviours
for each answer. The 48 task results above also reproduced exactly.
These times exclude process and world startup.

## An SDK test with a missing condition

In the [guided SDK exercise](../evaluation/repository_coding/guided_layouts.py)
a developer supplies two demonstrations of adding a third layout
and two demonstrations of a new loop and an expanded pair of tuples.
The loop has a placeholder `if False`. The graph learns how five
names correspond across the old assignment, the new loop and the
new assignment. It asks where to apply each lesson. Confirming the
same method body twice lets it change lines 289 and 296 in successive
versions. `--unit 'function_definition.body/*'` observes the body of
each method. `block/*` would stop at the enclosing class.

We then select line 302, identify `end` and `cap` and say that
4,096 fits under 8,192 and the reverse fails. The graph asks about
`end = cap = 4096`. We reload the same saved agent twice. Answering
true produces `end <= cap` and false produces `end < cap`.

The [completed file](../evaluation/reports/ocelot_native_20261229/sdk-layouts.json)
matches the SDK commit byte for byte. The original and the generated
files both pass all 12 tests on the parent SDK. The placeholder and
the strict comparison each fail six subtests. Two separate changes
to the observed property show why the new loop matters.

| Broken result in the focused case | Parent failures | New inputs without the loop | Complete test failures |
| --- | ---: | ---: | ---: |
| Omit the grouped layout | 0 | 0 | 2 |
| Reverse the reported order | 0 | 0 | 4 |

This required **2,152 bytes of demonstrations for 705 added bytes**,
two location confirmations, a condition address, input names and
three labels. The teacher designed the algorithm, selected the
layouts, fixed the batch indices and supplied the formatting. The
graph transferred that structure and learned the boundary test. The
exercise measures how these abilities combine. It does not establish
an independent repair or a saving in effort.

## Repeat

Use the [study environment](ocelot-native-learning.md#environment-for-the-history-exercises).
The [constructed comparison](../evaluation/repository_coding/guard_examples.py)
runs small generated functions. The second command executes the pinned
SDK tests and two altered behaviours in a disposable copy. Omit
`--check` for the file comparison alone.

```bash
python -m evaluation.repository_coding.guard_examples "$study/guard-examples.json"
python -m evaluation.repository_coding.guided_layouts "$study/sdk-layouts.json" --check
```
