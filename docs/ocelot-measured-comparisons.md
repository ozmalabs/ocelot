# Learning a comparison from readings of an expression

30 December 2026. Start at `3f815f7c`.

The [missing condition study](ocelot-alternative-conditions.md)
uses names and integer literals. Could Ocelot have used it for
the Python conditions that actually changed in recent history?
**None of 95 changed conditions in the aligned lines fit that
language on the new side.** A useful agent often has to leave an
existing expression alone while changing what its result means.

## What to try

In the preliminary count, 11 changes preserved a call or lookup
and changed an integer on the right of a comparison. Ten were
assertions. In that case just copying a new expected count might
do as well as learning. The other change was a less-than comparison.
These are syntax counts. Several can come from the same file.
Keep all the other changes in the denominator.

[TEBench](https://arxiv.org/abs/2605.06125) separates identifying
tests that need changes from writing the changes. Here a teacher
identifies the condition and specifies the desired outcomes. A
failed assertion on its own never authorises updating an expected
result. As in [Nopol](https://arxiv.org/abs/1811.04211), use the
required boolean outcomes at the condition. Accept a supplied
integer reading of the left operand. The agent does not run the
program to collect it.

[Active learning of thresholds](https://courses.cs.washington.edu/courses/cse541/25sp/resources/lecture_notes.pdf#page=66)
can use bisection. Our comparison can also accept or exclude a
single value. Preserve those alternatives until contradicted.

```mermaid
flowchart LR
 A[Freeze aligned parent and result spans] --> B[Grade copy of a single positive example]
 A --> C[Read the expression and the old comparison]
 D[Supply intended outcomes on integer readings] --> E[Bound the consistent comparisons]
 C --> E
 E --> F{Do they disagree}
 F -->|Yes| G[Ask about an input and save]
 G --> H[Restore and check the same site]
 H --> E
 F -->|No| I[Check the draft and preserve the measured expression once]
 I --> J[Apply privately and compare with history and control files]
```

* Give the graph one real or hypothetical integer input and both
  outcomes. Supply no list of possible constants. Fit one of
  `== != < <= > >=` against an integer with magnitude below
  2³¹. Require both outcomes before drawing a conclusion. A site
  must already compare a reading to an integer. No chained tests
  or added reads of a function, property or index.
* Keep the nearest opposing labels and a midpoint when there can
  be a boundary between them. For equality the only possible
  value is a unique positive input. For inequality it is a unique
  negative input. When a threshold is possible the extreme
  consistent cuts bound every intermediate cut. Check separately
  for a remaining disagreement on either tail. Ask before
  releasing an edit if any behaviours still differ. Check small
  domains exhaustively, large gaps, ties, disagreements, stale
  answers and the number and order of operand evaluations.
* Reuse the [call history](ocelot-call-history.md) tips and
  exclusion rules. Cover eligible Python path changes in the
  latest 2,000 first-parent commits per repository. Compare
  changed conditions starting at the same byte column on matching
  lines of equal-length hunks. Count syntactically different pairs.
  Select single comparisons with unchanged left syntax and
  different integer bounds. Include repeated occurrences as
  separate edits. Preserve hashes and counts by revision and file.
* Start with the two extremes of the permitted integer range and
  the old bound. When a truth value is absent, add the first
  witness at the new bound or an immediate neighbour. This gives
  away the target value for equality. Compare with keeping the
  old operator and copying the sole positive observation. Answer
  at most 36 further questions and restart between each. Keep
  teacher answers distinct from predictions.
* Apply each preview to the parent in isolation. Check the
  original bytes outside the condition, the operand and the
  truth value at both extremes, at all boundaries and on both
  sides of each. Count exact spans and entire files separately.
  Run the same lesson on the already corrected condition. Never
  run historical project sources. Compare with constructed
  examples covering the other operators in executable fixtures.
  Treat the historical sample as guided and already counted.

## Before teaching the graph

The [reader and grader](../evaluation/repository_coding/comparison_history.py)
found the same 95 changes in 2,912 candidate Python file entries.
The selection covered nine Ozagia expressions, one Ozma expression
and one SDK expression. They came from five revisions of five
file snapshots. The selection file hash was
`3a7bcfce740a9228af9e76016bdd45c77de93d7a3b0f4cc0428b97b53a5a6737`.

Copying the sole positive example reproduced all ten assertions
exactly. It chose a wrong boundary for the remaining condition.
Only that condition offers a historical opportunity to improve
on this shortcut. No test has been run to determine whether a
different expectation should be accepted.

## First replay of the recorded edits

The [first report](../evaluation/reports/ocelot_native_20261229/comparison-history.json)
at `a31c771f` reproduced exactly in another checkout. The graph
matched all 11 expressions byte for byte with no extra proposals
on the corrected controls. Only the SDK case `07c23e71` matched
the whole file. The ten assertion changes needed no extra answers
because their new expected values were supplied directly among
the 43 initial examples. The Ozma condition at `a459b65d`
needed **32 more answers** to reduce the bound from 6 to 5. The
control needed 32 as well. Against the simple shortcut Ocelot
added one correct comparison at considerable cost.

## Can an existing comparison reduce the questioning?

For one comparison, try disagreements at the original literal
and the two integers either side of it before bisecting a wide
gap. Only ask if the answers would distinguish alternatives.
Keep the whole consistent range and all prior labels. A distant
change may now cost more. Measure that cost on the same inputs.

Freeze a constructed comparison across all six operators. Use
the same initial points and question limit as in history. For
each operator shift the old literal by 1, 2, 3, 12, 1024 and
10,000,000, in both directions. Determine the old literal from
a digest, including negative values. Use the same call once in
the old and intended comparison, preserve the operator and
count the extra answers, errors and withheld patches. Compare
the same 72 tasks before and after changing question order.
Keep already inspected history as a separate replay.
