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

## First file results and next check

At `914ccded` the [first run](../evaluation/reports/ocelot_native_20261229/guard-holes-first.json)
found 23 conjunctions and 24 disjunctions in 23 Ozma files, 21
Ozagia files and three SDK files. No Studio or OzmaOS file
entered this selection. In isolation the graph recovered the
tested behaviour in all 47 cases with 200 extra answers. In the
files it could place only 14 conditions, three with the original
spelling. It used 62 extra answers. Asking again in those files
used 62 more and made no further change.

When the expression disappears, so does evidence that it used
particular names. The reader still sees arguments and surrounding
loop bindings. All 33 refusals involved a requested name missing
from those observations. A preliminary inspection of these same
cases found a compiler observation for every missing name in 28
of the 33 files.

[CPython's instruction reference](https://docs.python.org/3.14/library/dis.html#opcode-LOAD_FAST)
distinguishes a read of an initialised local from a read that may
raise `UnboundLocalError` starting in Python 3.12. Probe a single
name at the addressed position in memory, without executing the
module. Give the graph the instructions associated with that
name and its precise source range. Check that the graph requires
positive evidence for each new local, refuses a possible unbound
read and binds a teacher's answer to the same observations.
Keep unknown, global and closure reads insufficient to introduce
a new name. Repeat the same 47 cases and mark this as a replay.
Separately test assignment on one path, deletion, exception
cleanup, a loop back edge, shadowing, stale observations and
unavailable instruction positions.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.condition_holes "$out/inputs" --prepare ..
python -m evaluation.repository_coding.condition_holes "$out/inputs" --run "$out/run.json"
```

## Replaying the 47 files

With [the same inputs](../evaluation/reports/ocelot_native_20261229/guard-holes-locals.json)
at `f8068b37`, the learner could place 42 results. The original 14
kept exactly the same grades and costs. All 47 isolated results
and question counts were unchanged.

| Working file on CPython 3.14.10 | Original spelling | Other spelling matching the integer tests | Wrong on a tested input | Unavailable | Extra answers |
| --- | ---: | ---: | ---: | ---: | ---: |
| First attempt | 3 | 11 | 0 | 33 | 62 |
| Replay with compiler observations | 15 | 27 | 0 | 5 | 178 |

The 42 previews covered 19 conjunctions and 23 disjunctions.
All 8,087 integer checks on the applied changes passed and every
byte outside the condition stayed in place. The repeats needed
another 178 answers and suggested no further edits. Three of the
other sites needed a cell or closure name, one used module scope
and one lacked a matching instruction. There was no execution of
the source modules. In particular, we have no evidence that all
the names in those files are actually integers. Behaviour of
overloaded comparisons or reordered operands can differ.

For a condition addressed by `--target-site`, the
[reader](../domains/function_site.py) supplies the lexical bindings
and instruction observations for added names. Only CPython 3.12
and later with detailed positions can supply the additional
evidence. The [graph](../scripts/gen_function_practice_seed.py)
requires each new name to have an unambiguous local read. It
rejects `LOAD_FAST_CHECK` even for a newly referenced parameter
or loop variable. Both the question and the preview are tied to
the observed file and input evidence. Existing references in the
original expression are treated as given. This does not prove
that the original program was valid or that changing the order of
a short-circuit test would be harmless.

A separate checkout at `f8068b37` reconstructed the selection
from the five Git histories and produced the identical report.
