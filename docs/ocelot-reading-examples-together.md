# Reading a word across demonstrations

31 December 2026. At `9773b5e5` a [method exercise](ocelot-historical-scope.md#original-teachers)
lost 62 requests to two real examples. The instructor named the
method in each instruction and also supplied both call spellings.
The first old spelling happened to name the entire class. That
example supported two answers to the question “Which word tells me
where to make the change?” The second example supported just the
qualified name. The graph discarded the first example's alternatives
before it examined what both had in common.

## Why keep several readings?

[Learning by demonstration with version spaces](https://research.ibm.com/publications/programming-by-demonstration-using-version-space-algebra)
keeps hypotheses consistent with the demonstrations. The 2026
[PLDI paper on eliciting choices](https://pldi26.sigplan.org/details/pldi-2026-papers/36/Choose-Don-t-Label-Multiple-Choice-Query-Synthesis-for-Program-Disambiguation)
studies how to resolve remaining ambiguity through questions.
Here the goal is smaller. First see which questions the instructor
has *already* answered by giving another example. Compare possible
meanings of a word position. Leave the choice to the teacher if
several meanings still fit.

## Plan

```mermaid
flowchart TD
 A[Record the first unexplained word] --> B[List stable declarations named by each example]
 B --> C[Keep the positions and kinds consistent across all examples]
 C --> D[Require one shared interpretation with different names]
 D --> E[Reconstruct the complete demonstrations]
 E --> F[Ask about another declaration after a restart]
 F --> G[Reverse teaching and add a conflicting observation]
 F --> H[Repeat all four history selections]
 H --> I[Measure exact isolated edits, incorrect edits and whole files]
 G --> I
```

Use the existing graph operations. Include a case where the same
word appears twice in one instruction. Test both the first word and
the second as the possible address. A class name should never select
a neighboring method by accident. Hold the actual instruction words,
example order, locations, file limits and test split fixed for the
history replay. Compare the 210 methods in both orders, the 98
functions, the 195 other methods and the 77 other functions. Keep
the answer after an extra confirmation separate from the first
answer. This work is on previously graded data.

## What changed

At `90cf5949` the graph compares all eligible meanings of an
instruction word across the demonstrations. A meaning includes the
position and the two declaration kinds. It survives only if every
example supports it and the name varies. A single surviving meaning
can supply the address. Other checks still require a unique change
and a unique declaration. Two meanings remaining after the last
example leave the lesson unsupported. There are no library names or
method lists in the rule.

The [first order](../evaluation/reports/ocelot_native_20261229/common-word/methods-grade.json)
and [reverse order](../evaluation/reports/ocelot_native_20261229/common-word/methods-back-grade.json)
agreed on every edit. Each request supplied the name and both
spellings. The counts below use byte equality on the isolated
change in the parent file. Whole files are a subset of exact edits.

| Instruction | Exact before | Exact now | Whole now | Different | Withheld |
|---|---:|---:|---:|---:|---:|
| Name | 56 | 72 | 12 | 0 | 138 |
| Name and position | 59 | 75 | 14 | 0 | 135 |
| Replace everywhere | 81 | 81 | 26 | 129 | 0 |

Of the 62 affected requests without a position, 16 now matched, 26
asked for clarification and 20 refused. One [additional reply](../evaluation/reports/ocelot_native_20261229/common-word/review-grade.json)
to a [single-use question](ocelot-approve-one-use.md) raised the
72 to 73 without another whole file. The 210 completed files stayed
unchanged. The other three selections were byte-identical to their
prior submissions. The focused checks passed in both teaching orders.
These historical comparisons do not establish that an isolated
edit meets the project's other requirements.
