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

For a runnable example see [Teach a small function](ocelot-coding-ability.md#teach-a-small-function).
The [question study](ocelot-active-examples.md) and
[conditional returns](ocelot-conditional-functions.md) extend this
arithmetic experiment. A pending question blocks release of a patch
and reuse as a helper.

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
  C --> D[Check the saved expression against all labels]
  D -->|Fails| S[Search for a revision]
  S --> E[Keep revision and ask for new evidence]
  E --> C
  D -->|Conflict| F[Withhold and stop reusing]
  D -->|Passes with dependencies available| G[Offer eligible operations after confirmation]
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
* Hold back new labels until a first program exists. The initial
  experiment repeated the search on all observations. The current
  graph first checks the saved expression on new and old labels and
  checks availability of its dependencies. When it can retain the
  expression, `halt_reason` is `verified` with zero new search candidates.
  Otherwise it can inspect the supplied implementation or search again.
  A revised answer requires further evidence. Confirmation on additional
  distinct inputs cannot rule out another solution.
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

### Before the comparison

At `ec25783d` we found a way around the restriction on nested operator
templates without changing the engine. Ocelot re-reads its earlier
output with the existing syntax adapter. It expands calls to bounded
local helpers, checks that expression against all the labels in the
graph and requires a stable search result. A successful read supplies
a primitive body for the next registry. Each emitted file retains
the source of the helpers it needs. Withdrawing access to a prerequisite
also makes dependent operators unavailable.

We reduced the initial constants from four to `−1, 0, 1` after
a three-argument product hit the limit. In development this changed
the pilot search from 1,797 to 1,551 candidates. Keep these settings
for all parts of the [comparison](../evaluation/repository_coding/function_practice.py).

Teach six unary functions from six examples and three later labels
each. Measure five compositions of each function, giving six unary
or eight binary examples. For every target restore an empty world,
a world with the related function, one with the next function in the
list and a world shown all six. Repeat the empty and combined conditions
for six simple controls. Keep unsuccessful acquisition in the results.
Compare every emitted candidate with the reference on every remaining
input in the integer interval `[−10, 10]` or its Cartesian square.
These are **deliberately constructed** tasks. Success would show
whether reuse can pay off when a useful building block is available.

## First results

[Search and execution totals](../evaluation/reports/ocelot_native_20261229/functions-first.json),
protocol `40e35753` and agent `ec25783d`. No emitted program
disagreed with the reference on the measured grid. All other requests
ran out of candidates or reached the size limit.

| Prior instruction | Passed out of 30 | Candidates for the 30 requests |
| --- | ---: | ---: |
| None | 4 | 210,468 |
| One related function | 30 | 56,418 |
| One different function | 4 | 216,273 |
| All six functions | 14 | 166,962 |

With all six lessons, the agent lost two of the six simple controls
that the empty world solved. Only three of six lessons became reusable
when taught together. The three missing functions had first drafts.
A second search on more labels ran out of budget. Teaching all six cost
54 labelled examples and 45,680 candidates. In isolation all six
lessons qualified. Giving exactly the right lesson is strong supervision.

## Plan after inspection

1. The second search predates the reader check. If the recovered program
   computes all observations, use it directly. Check the freshness of
   its dependencies and require new inputs. Reopen search on failure.
2. Compare intermediate outputs on the supplied inputs, inspired by
   [BUSTLE](https://arxiv.org/abs/2007.14381). Try calls to prior
   functions as intermediate values. Preserve a route for ordinary
   arithmetic when nothing in memory helps. Count candidate expressions,
   projected calls and input rows separately.
3. Repeat the inspected tasks under the same total limit. Check new
   compositions, library order and simple controls separately. A
   template supplied by the evaluator cannot enter the library.

## A second comparison

Graph at `a096b03e`. Freeze the [next tasks](../evaluation/repository_coding/function_composition.py)
before scoring. Teach four different unary functions and two asymmetric
binary functions. Each gets twelve labelled inputs, then four more.
Keep lessons that fail to qualify in the cost. Repeat in reverse order.
Use the same graph with no lessons as the control.

Each task starts from its own restored copy. Give the agent twelve
input and output pairs and a signature. Check every emitted function
on all remaining inputs in the Cartesian product of [−8, 8] for its
arity. Count wrong implementations separately from refusals. Compare
12 variations of individual unary functions, six tasks involving a
binary function, six combinations of two lessons and six ordinary
controls. A correct result can have a simpler implementation than its
reference. Report the number that actually use two distinct helpers.
This is a constructed exercise in composition. The change in teaching
order tests interference. It gives no evidence about understanding a
ticket or finding the relevant lines in a repository.

### First comparison after changing the search

[Development replay](../evaluation/reports/ocelot_native_20261229/functions-projected.json),
agent `a096b03e` with accounting at `da56cbd2`. Read the actual Python
back as a native Term. Verify it on all labels including the new inputs.
When every check succeeds and the dependencies still qualify, keep the
program without searching again. Otherwise search with the new evidence.
Calls to a learned helper can themselves become part of a subsequent
lesson because the reader expands their bodies before registration.
The reader limits nested calls to four.

The graph computes temporary inputs such as `x * x` and `fee(x)`
for the supplied rows. It can combine two such intermediate results or
apply another learned function to one. All four conditions can use
arithmetic intermediates. A search leaf can now represent a call or
an arithmetic expression. This changes the effective program size
relative to the first run. The limit on proposals stays at 8,000 per
request, including up to 64 columns. The first search tries up to
5,000 expressions of size at most three. A separate arithmetic search
uses up to 2,936 candidates of size at most five, or up to 5,936 if
the first search tried at most 2,000. These counts measure candidate
proposals. They exclude the work of reading programs and the individual
operator evaluations within each proposal.

| Lessons | Passed out of 30 | Used a helper | Candidates | Columns | Column values |
| --- | ---: | ---: | ---: | ---: | ---: |
| None | 7 | 0 | 164,254 | 510 | 4,020 |
| Related | 30 | 28 | 11,631 | 564 | 4,440 |
| Different | 7 | 0 | 138,312 | 564 | 4,440 |
| All six | 30 | 28 | 40,852 | 834 | 6,540 |

All six lessons qualified together using 54 labels, 5,776 candidates,
45 columns and 54 read-back checks. Both empty and combined conditions
solved all six controls. These are the tasks used during development.

### Results on the separate set

[First results](../evaluation/reports/ocelot_native_20261229/composition-first.json)
on `da56cbd2`. Forward and reverse produced the same pass and refusal
decisions. Every returned program agreed on the finite grid. Both
orders admitted all six lessons. Teaching cost 96 labels and 5,946
candidates forward or 6,525 in reverse.

| Task family | Empty | Forward | Reverse |
| --- | ---: | ---: | ---: |
| One unary lesson | 7/12 | 10/12 | 10/12 |
| One binary lesson | 3/6 | 5/6 | 5/6 |
| Two lessons | 1/6 | 3/6 | 3/6 |
| Controls | 6/6 | 4/6 | 4/6 |
| All | 17/30 | 22/30 | 22/30 |

Three programs in each taught condition used two distinct helpers,
including a nested call. There were seven gains and two losses.
Both losses were ternary controls. More available operators and input
columns make it harder to reach simple expressions. In the next replay,
try pruning intermediate values using constraints imposed by the
requested outputs. Keep the first results above separate.

### Replaying the two inspected sets

Graph at `9d263f41`. A call or arithmetic expression gives a vector
of values on the given examples. Check individual calls first. For
addition, the required complement must occur as one available vector,
including its value on every example. The same idea works for subtraction
in either direction. For multiplication check divisibility, including
zero. For minimum and maximum use the direction of the bound. The
ordinary native enumerator still has to find a program for every row.

The graph now reserves space for 64 computed columns and six constraint
checks per column. It tries up to 1,000 candidates for direct calls,
then 3,500 pair candidates. If those tries consumed at most 2,000,
the final arithmetic reserve is 5,552. Otherwise the reserve is
3,052. Every request fits under the same 8,000 allowance. These counts
do not measure wall time. One vector comparison can inspect many rows.

The first replay restored both controls but left two misses in the
forward order. Duplicated arithmetic expressions filled all 64 slots
before the last lesson could contribute a column. Sharing a slot for
`x * y` and `y * x` and omitting identities left room for the last
lesson. A larger library can still run into this limit.

* [First set replay](../evaluation/reports/ocelot_native_20261229/functions-replay.json)
  gave 7/30 without training, 7/30 with one different lesson and
  30/30 with one related lesson or all six. All six controls passed.
  With all six lessons, 87 of 414 screened columns remained. Search
  tried 9,121 candidates in addition to 606 projected columns.
* [Second set replay](../evaluation/reports/ocelot_native_20261229/composition-replay.json)
  gave 17/30 without training and 30/30 in each order. Of 736 screened
  columns, 128 remained. Five answers called two distinct helpers.
  Both orders used 988 columns, costing 11,856 individual values.
  The forward search tried 14,485 candidates and the reverse tried
  14,303. The empty condition tried 96,376 plus 420 columns.

Repeat both comparisons with fresh output paths.

```sh
python -m evaluation.repository_coding.function_practice /tmp/ocelot-functions.json
python -m evaluation.repository_coding.function_composition /tmp/ocelot-composition.json
```
