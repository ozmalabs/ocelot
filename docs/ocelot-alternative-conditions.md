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
