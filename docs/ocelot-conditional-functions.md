# Learning a conditional return

29 December 2026. Start at `f87ed849`. Ocelot's
[arithmetic search](ocelot-learned-functions.md) can learn a value
to compute. Can the same graph learn **which** value to return?

## Evidence and design

[Alur, Radhakrishna and Udupa](https://www.cis.upenn.edu/~alur/Tacas17.pdf)
separate the search for expressions that explain parts of a specification
from the search for conditions that select those expressions.
[Choose, Don't Label](https://pldi26.sigplan.org/details/pldi-2026-papers/36/Choose-Don-t-Label-Multiple-Choice-Query-Synthesis-for-Program-Disambiguation)
investigates disambiguation by offering choices. Here Ocelot can show
the possible results for a particular input. A teacher is free to give
an answer outside that list.

In development, direct enumeration with comparisons and `IfThenElse`
hit an 8,000 candidate limit on two simple choices. It also treated
a Python Boolean as an answer to an integer example. Giving the
search precomputed comparisons and keeping the two types separate
solved six of seven small training sets. A third function still
disagreed on an unseen input. Keep these pilots separate.

```mermaid
flowchart LR
    A[Observe inputs and integer results] --> B[Find values covering the examples]
    B --> C[Find comparisons separating the required cases]
    C --> D[Read the conditional back and check every result and type]
    D --> E[Compare consistent answers on new inputs]
    E --> F[Ask for one label and restart]
    F --> A
    E --> G[Preview and test independently]
    G --> H[Check reuse and withdrawal]
```

* The instructor can state that the result should be a selection among
  the inputs and a short list of integer literals. No condition, branch
  order or value to select on a new input is supplied. Preserve the
  original search for arithmetic exercises.
* A row where both possible returns are correct gives no evidence for
  the condition. Require evidence that both outcomes are needed.
  Use the [existing question strategy](ocelot-active-examples.md) and
  withhold a patch when a competing explanation gives a different answer.
  Keep all solving and verification in graph rules.
* Compare the arithmetic learner, the engine's direct enumeration of
  comparisons and conditionals, and the new rules. Count search costs
  separately. A mask comparison and a program enumeration do different
  work. Verify the emitted program in an independent process or test
  harness. Never run sibling code.

## Fixed protocol

The [comparison](../evaluation/repository_coding/conditional_functions.py)
selects eight distinct behaviours per group by digest where available.
Use one to three arguments, the literals −1, 0 and 1, and either one
comparison or a conjunction of two. Exclude behaviours already represented
by a single value. In the second group also exclude behaviours expressible
by one comparison. Measure distinctness over the Cartesian product of
−5, −3, −2, −1, 0, 1, 2, 3 and 5.

Give six labelled points per task. Include one example where each arm
alone supplies the answer. The task contains the signature, examples,
a file returning 31 and, for selection, the three permitted literals.
Use the default probe grid. Run the original arithmetic learner and direct
enumeration once. Allow the selector up to four answers, reloading the
world before each answer. Check candidate behaviour over the full grid at
each turn, including the supplied labels. Report exact drafts separately
from released previews. Expose noninteger outputs explicitly.

To reproduce one condition, run
`python -m evaluation.repository_coding.conditional_functions MODE OUTPUT.json`
with `arithmetic`, `direct` or `select`. This harness executes only
programs produced for these fixed local examples.

## Further test after inspecting the errors

The one-comparison graph released 16 wrong choices on the
two-comparison group after questions. Add possible second conditions
even when one alone fits. In the resulting replay eight previews were
correct immediately. With up to four labels 28 were correct, with 20
still held and no incorrect releases. That cost 134 answers.

For comparison take the **number** of answers each exercise received,
then start again with the same six labels and supply the same number of
other inputs, sorted by digest of the exercise and point. Draw from
the same default probe grid, omitting the original six. Never take the
question itself as a label. Restart for each answer in both conditions.
Count draft correctness and releases separately. If agreement is reached
early in the comparison, still charge and supply the remaining answers.
Then measure the cost of following the questions further on the
unsettled exercises. Treat both as replays.

## Results on the 48 constructed functions

The protocol was fixed at `a3bbaddb`. Half of the functions needed
one comparison and half needed two. Every condition includes the 288
initial labels. The extra label column sums the further answers.

| Method | Extra labels | Correct drafts | Correct previews | Wrong previews | Held |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Arithmetic](../evaluation/reports/ocelot_native_20261229/conditional-arithmetic.json) | 0 | 4 | 3 | 6 | 39 |
| [One comparison](../evaluation/reports/ocelot_native_20261229/conditional-first.json) | 0 | 15 | 12 | 9 | 27 |
| One comparison with up to four answers | 38 | 24 | 24 | 16 | 8 |
| [Two comparisons](../evaluation/reports/ocelot_native_20261229/conditional-both.json) | 0 | 17 | 8 | 0 | 40 |
| [Pseudorandom](../evaluation/reports/ocelot_native_20261229/conditional-random.json) | 134 | 22 | 11 | 0 | 37 |
| Two comparisons with up to four answers | 134 | 41 | 28 | 0 | 20 |
| [Further answers](../evaluation/reports/ocelot_native_20261229/conditional-extended.json) | 169 | 48 | 48 | 0 | 0 |

[Direct enumeration](../evaluation/reports/ocelot_native_20261229/conditional-direct.json)
tried 191,617 candidates across the 48 functions. Eight expressions
were correct. It returned 21 wrong integer expressions and eight
noninteger expressions, and found no answer on eleven. This direct
engine control has no file review stage. The arithmetic condition
tried 120,651 candidates plus projections. The one-comparison graph
counted 3,710 possible ordered return pairs and tests of those pairs
against comparisons on the first round. The two-comparison graph
counted 96,872 before pruning. These counts omit the different costs
of testing examples, probing, rendering and verification.

At `3e9f7377` all 16 wrong releases after questions were in the
two-comparison group. At `19d0706c` the graph considered conjunctions
of two comparisons. A candidate was admissible only if it reproduced
the observations. A disagreement on any default probe withheld the
edit. Deduplicate by behaviour on the grid before counting votes.
The full replay took zero to seven answers per exercise. Its first
four answers or fewer reproduced the shorter run on all 48. Use
`random` and `extended` for the two additional conditions.

The generator and learner share a small language of comparisons,
argument references and constants. These are structured teaching
exercises with an instructor able to supply exact labels and an
independent execution check on a finite domain. They establish
neither arbitrary program synthesis nor autonomous repair.

## A cutoff outside the default probes

`x if x < 100 else 20` and `x if x <= 100 else 20` agreed at
10, 61, 101 and 250. Both fit the same selection exercise. The
old default probes near zero exposed no disagreement. Offering 100
as a potential input immediately exposed it.

The [graph](../scripts/gen_function_practice_seed.py) now considers
each permitted literal and up to as many distinct integers in each
gap and tail as there are parameters. With three inputs this
includes each possible tie and ordering among them, relative to the
literal boundaries. For any input, replace the distinct values in an
interval with that many representatives in order. The comparison
results are unchanged. If two returned values differ, their images
will still differ. This argument assumes **only** comparisons, returning
arguments or listed literals unchanged, and the full set of probes.
Supplying a restricted `probes` list limits the check. It does not
extend to arithmetic or to an intended function outside this language.

On the [same tasks with these probes](../evaluation/reports/ocelot_native_20261229/conditional-orders.json),
up to four replies yielded 42 correct drafts and 29 correct previews
from 134 additional labels. The [matched comparison](../evaluation/reports/ocelot_native_20261229/conditional-orders-random.json)
gave 29 correct drafts and 17 correct previews. Both withheld every
wrong draft. With up to eight replies per task, 170 in all, the
graph again released 48 correct previews. Reproduce these last two
reports with `extended` and `random`. The earlier grid and results
remain available at `3caaa405`.
