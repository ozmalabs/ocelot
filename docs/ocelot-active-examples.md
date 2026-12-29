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
