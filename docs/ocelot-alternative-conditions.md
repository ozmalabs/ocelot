# Learning when either condition suffices

30 December 2026. Start at `715527b3`. The
[location tests](ocelot-find-a-condition.md) included the
reverse of `x > y and y > z`. Even examples covering all 13
possible orders and ties could not elicit a solution. The
reader and evaluator already support `Or`. The predicate learner
has no way to express that *either* test suffices.

The initial five-snapshot syntax count found 39 two-part
conditions joined with `and` in the comparison language. The
same scan allowing `or` found 82 more. This includes untyped
values. There is no conclusion about the prevalence of such
bugs. [Program Synthesis](https://www.microsoft.com/en-us/research/wp-content/uploads/2017/10/program_synthesis_now.pdf)
motivates making the set of possible programs explicit. More
possibilities can also require more labels.

## Plan and comparison

```mermaid
flowchart LR
 A[Freeze the original tasks and their complements] --> B[Run the current learner]
 B --> C[Reuse the two operand masks to describe a union]
 C --> D[Check all candidate behaviours on the same probe grid]
 D --> E[Ask where competing behaviours disagree]
 E --> F[Read back and check a complete condition]
 F --> G[Compare the original and complementary tasks]
 F --> H[Check examples from the five Python snapshots]
```

* Reuse the [guard experiment](ocelot-guard-examples.md#constructed-checks).
  Its 48 tasks include 24 with a single comparison and 24 whose
  labels require two. Negate the entire truth table of each
  two-comparison task to get 24 further tasks. Preserve the inputs
  and use the same limit of six additional answers. Repeat each
  task from a saved graph before each answer. Compare these first
  results separately from any replay with more teaching.
* A disjunction must exclude every negative row on both sides.
  The second test must cover all positives its partner missed.
  Use the same signatures to aggregate behaviours, including
  alternatives that agree on all supplied labels. Do not give
  the learner the expected operator. Keep integer-return synthesis
  and the maximum of two atomic tests unchanged.
* Track the cost for previously solved tasks. Count wrong patches
  and withheld results separately. Check ties, order changes,
  repeated predicates, unsupported arithmetic, stale answers
  and changes outside the grammar. A correct draft can still be
  withheld when the evidence does not determine the behaviour.
* For actual source locations hide complete two-part conditions
  and teach their behaviour over integers. Report remaining edits,
  controls, teacher information and the limited meaning of those
  checks before claiming a practical benefit.

## Results

The [paired results](../evaluation/reports/ocelot_native_20261229/guard-alternatives.json)
keep the exercise digests, submission hashes, distributions of
answers and totals. The original 48 responses with the six-answer
limit reproduced the [published file](../evaluation/reports/ocelot_native_20261229/guard-examples.json)
at `45fbd32e` byte for byte.

| Graph and limits | Original 48 correct | Complementary 24 correct | Incorrect proposals | Withheld | Extra labels |
| --- | ---: | ---: | ---: | ---: | ---: |
| `45fbd32e` up to six | 39 | 0 | 17 | 16 | 274 |
| `fe5216fa` up to six | 27 | 16 | 0 | 29 | 318 |
| `45fbd32e` up to twelve | 48 | 0 | 20 | 4 | 288 |
| `fe5216fa` up to twelve | 48 | 24 | 0 | 0 | 379 |

With the expanded language the learner used one to ten answers.
At the same total of 379 extra labels, giving the answers in a
fixed digest order led to twelve correct patches and sixty
withheld. Every task also had four initial labels, its location,
a placeholder, the parameter names and two possible constants.
The tasks were constructed in the learner's own language.
These results do not establish correctness outside that language.

At six answers the new graph left 12 more of the original tasks
open. For example, the four labels at −4, 0, 1 and 7 for
`n < 0 or n > 7` are compatible with `n < 0`. The graph now asks
about 8. The [restart test](../tests/test_function_site_migrated.py)
checks both answers. An [independent enumeration](../tests/test_function_practice_migrated.py)
with three names and three literals checks all 5,184 possible
programs. Two labels leave 834 distinct behaviours. The graph
asks about an input separating them into two equal groups.

Repeat at each revision from the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises).

```bash
out="$(mktemp -d)"
for n in 6 12
do
  python -m evaluation.repository_coding.guard_examples "$out/base-$n.json" --budget "$n"
  python -m evaluation.repository_coding.guard_examples "$out/reverse-$n.json" --budget "$n" --reverse
done
```

## Snapshot protocol

Exclude all 82 blobs from the condition location exercises. At
the same five tips, choose at most one two-part condition per
ordinary Python file under the same byte and path limits. Use
one to three distinct names, up to three integer literals,
two comparisons, and one connective. Keep only cases where
both comparisons make a difference and the full expression is
not constant. Order by digest. Exclude duplicate source blobs.
Take up to 24 per connective.

Replace the entire condition with `False`. Supply its position,
input names, allowed constants and four labelled integer points
with both outputs. Keep the connective, operand order and original
condition from the agent. Answer up to twelve questions, reloading
between answers. Verify the applied patch at the original span,
including the surrounding bytes and an independent table of inputs.
Try the filled file again. Record cases the adapter could not
read with a placeholder. Run the same lessons in isolation to
measure this cost. The evaluator may interpret comparisons over
integers. It must not execute any project file.
