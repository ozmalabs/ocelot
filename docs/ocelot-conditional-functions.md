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
