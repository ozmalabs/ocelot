# Which example should Ocelot ask for?

29 December 2026. The [function learner](ocelot-learned-functions.md)
can accept a counterexample after a restart. Until now the instructor
had to find it. The [scope experiment](ocelot-native-learning.md#asking-about-identical-text-in-a-new-context)
also showed why a request for more information has a cost. It can
prevent a wrong edit while delaying a correct one.

## Research and choice

[Program Synthesis, $3.2.1](https://www.microsoft.com/en-us/research/wp-content/uploads/2017/10/program_synthesis_now.pdf)
describes asking for a label where two programs agree with every
given example but differ on a new input. [PROSE sessions](https://www.microsoft.com/en-us/research/project/prose-framework/interactivity/)
keep constraints across interactions. [Generalized binary search](https://nowak.ece.wisc.edu/GBS_arxiv_v4.pdf)
chooses balanced splits for binary answers. Here an answer can be
any integer. Count the number of *pairs* of possible behaviours the
answer would distinguish. Treat programs with identical behaviour
on the entire probe grid as a single vote. The recent [ClarifySDK
preprint](https://arxiv.org/abs/2612.04314) evaluates both interaction
efficiency and correctness, including cases with adequate instructions.
These are local experiments. We have no score on ClarifySDK.

## Dependencies and limits

```mermaid
flowchart LR
    A[Agree on evidence and budget] --> B[Freeze the comparison]
    A --> C[Check the draft against all observations]
    C --> D[Find alternatives consistent with the observations]
    D --> E[Compare their predictions on unlabelled inputs]
    E --> F[Ask one question where predictions differ]
    F --> G[Save and reload before receiving a label]
    G --> H[Check or revise the draft and any proposed edit]
    B --> I[Run the same comparison with fixed and random inputs]
    H --> J[Execute on separate inputs and record questions]
    I --> J
```

* Keep search, selection, verification and eligibility in the graph.
  Generate unlabelled probes from the integers −2 through 2 for each
  argument. Skip observations already supplied. A label must come
  from outside the graph. No proposed answer becomes evidence.
* Compare the checked draft with a finite set of simple competitors.
  Include each parameter, its negative, the small literals −1, 0 and
  1, and one application of addition, subtraction, multiplication,
  minimum or maximum to two of those operands. Bound the separate
  cost of this comparison. It does not establish uniqueness.
* Keep a checked draft inspectable. A live disagreement prevents a
  proposed file change and promotion for reuse. A file that already
  passes can stay in place. Withhold questions on inconsistent or
  unverified evidence.

## Frozen comparison

Use the [local tasks](../evaluation/repository_coding/function_questions.py).
Each group gives several targets with exactly the same initial labels.
The graph sees one set of labels and a file returning zero. Restore the
same saved world separately for each target and condition. Compare the
initial draft, one input in a fixed order starting with zero, one
pseudorandom input ordered by the digest of the group and probe, and at
most one input chosen by the graph. Each condition receives the true
answer for its chosen input. If the graph asks nothing, retain its
first draft. Record the additional labels and remaining questions.

Report draft accuracy independently from permission to change a file.
Apply previews to the fixture using Git and execute the resulting
function. Require exact agreement on the labelled rows and on the
integer grid −5 through 5 excluding the whole probe grid and all
initial rows. Repeat each task with a broader initial sample as a
control. The controls assess wasted questions. Neither set represents
ordinary issue descriptions or independently supplied tickets.

## First attempt

[Before questions](../evaluation/reports/ocelot_native_20261229/questions-before.json) at
`35c975f3`, the learner offered a result on all 38 ambiguous tasks.
26 failed on independent inputs. The [first comparison](../evaluation/reports/ocelot_native_20261229/questions-first.json)
at `bdad8549` kept every competing behaviour in the stated language.
There are 38 target functions in twelve groups. These are correlated
fixtures. The broader sample uses the same targets with seven initial
examples each.

| Ambiguous instructions | Extra labels | Correct drafts | Correct released | Wrong released | Questions still open |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial examples | 0 | 12 | 0 | 0 | 38 |
| Fixed | 38 | 15 | 1 | 0 | 37 |
| Pseudorandom | 38 | 24 | 10 | 2 | 26 |
| Graph selection | 38 | 31 | 21 | 2 | 15 |

All 38 broader examples passed on the first attempt and attracted
zero questions. A release includes leaving an already correct
return in place. The two wrong releases after graph selection were
a cubic function and an addition involving a minimum. Neither was
in the language of competing behaviours. The draft met all given
examples in both cases.

The next check adds a second operation where the first comparison
found no disagreement. Keep the first study closed. Measure any
additional requests on the broader controls and whether both wrong
releases are withheld. Preserve the available search budget separately.

## Second operation after inspection

[Replay](../evaluation/reports/ocelot_native_20261229/questions-deeper.json). If the first
comparison has only one behaviour, the graph checks alternatives with
one more application to an intermediate and a parameter or small
literal. That adds up to 180 intermediate expressions and 6,480
outer applications. The graph screens these against the labels
before projecting each consistent expression to the full probe set.
It drops out-of-range intermediates.

This withheld both wrong releases. After one selected answer, 31 of
38 drafts were correct. The graph released eight correct edits and
asked a follow-up question in 30 cases. With broader initial examples
it asked four additional questions and released 34 correct results.
After one selected answer on those four it released all 38 correctly.

A separate exploratory run allowed up to five answers. One false
release remained. The square capped at two matches the absolute value
on every integer from −2 through 2. One more input in that range
cannot tell them apart. A caller needs a way to choose inputs that
reflect the intended domain.

## Follow-up questions and permitted inputs

At `3620c24d` the default grid also includes ±4. A caller can supply
one to 128 distinct `probes`, each a dictionary of named, unlabelled
integer inputs. The graph retains these with the lesson, asks only
about fresh inputs and checks for changes after restart. This
restricts the question set. It does not certify behaviour beyond the
specified inputs. Explicitly supplying the original grid reproduced
the second comparison byte for byte.

For a [further replay](../evaluation/reports/ocelot_native_20261229/questions-turns.json),
restore before each answer and allow at most six answers. Give
pseudorandom selection the exact number of labels consumed by active
selection on each task. Hold back the full integer grid from −7 to 7
excluding both the initial rows and the entire default probe pool.
Run Git on each preview in a temporary directory, then execute the
fixture on those held inputs.

| Development replay | Labels | Correct drafts | Correct released | Wrong released | Still open |
| --- | ---: | ---: | ---: | ---: | ---: |
| Graph selection | 94 | 38 | 38 | 0 | 0 |
| Pseudorandom | 94 | 33 | 12 | 0 | 26 |

Active selection used one answer on six tasks, two on 16, three on
nine, four on six and five on one. One correct result kept the
original file. Two full runs produced the same report. This is a
diagnostic on inspected tasks in a small arithmetic language. The
cost of an actual person's answers is unknown.

```sh
python -m evaluation.repository_coding.function_questions /tmp/questions.json
python -m evaluation.repository_coding.function_questions /tmp/turns.json --follow-up
```
