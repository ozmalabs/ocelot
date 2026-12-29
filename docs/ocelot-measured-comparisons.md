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

## Cost of asking near the old value

At `1fae3c14` the graph checked 5 and 4 in that order on the
Ozma example. The [historical replay](../evaluation/reports/ocelot_native_20261229/comparison-history-near.json)
used **two additional answers** instead of 32 and two on the
control. The grades, initial examples and unchanged controls
were the same.

Both versions [reproduced all 72 constructed edits](../evaluation/reports/ocelot_native_20261229/comparison-distance.json).
Each row includes 12 edits. The four equality and exclusion
cases in each row needed no additional answers.

| Distance from the original integer | Extra answers with bisection | Extra answers asking nearby first |
| ---: | ---: | ---: |
| 1 | 249 | 12 |
| 2 | 249 | 140 |
| 3 | 248 | 264 |
| 12 | 248 | 264 |
| 1,024 | 248 | 264 |
| 10,000,000 | 248 | 264 |
| **Total** | **1,490** | **1,208** |

Twelve cases saved 29 or 30 answers each. Thirty-six cost one to
three extra answers. The single most expensive lesson rose from
32 answers to 34. A teacher who already knows two adjacent readings
with opposite decisions should supply them up front. A large range
of possible thresholds can demand a long conversation.

The [graph](../scripts/gen_function_practice_seed.py) reads the old
literal from the original comparison term. That affects which question
to ask and the operator breaks ties in spelling. The old file cannot
supply any of the teacher's answers. `cuts` holds representative
literals. The candidate and behaviour counts refer to representatives.
[Exhaustive checks](../tests/test_function_practice_migrated.py)
consider all 180 partial labellings of five integers with both
truth values represented. For those inputs, the graph always
identified a consistent comparison if one existed and asked a
distinguishing question exactly when the behaviour was ambiguous.
[Executable fixtures](../tests/test_function_site_migrated.py) cover
six comparison operators across names, property reads, lookups
and calls. They also check the number of reads. We still need the
teacher's assurance that the result is an ordinary integer.

## Repeat

Use the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises).
Run the three commands at `ef8e7f9c` for the first policy and
`1fae3c14` for the second, using a new directory each time.
The first history run at `a31c771f` predates `--constructed`.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.comparison_history "$out/private" --prepare ..
python -m evaluation.repository_coding.comparison_history "$out/private" --run "$out/history.json"
python -m evaluation.repository_coding.comparison_history --constructed "$out/distances.json"
```

## From one accepted comparison to other sites

Two of those files have four changed assertions apiece. Each of
two others has one. To test both paths in the same agent, teach
only the first assertion in source order for each of the four
files. Apply the preview privately as the first worked example.
Reload the agent and ask [what else matches](ocelot-one-example.md)
with `comparison_operator` as the unit. Give no other addresses.
Allow one more response after a restart if the agent offers a
change. Approve it only when the displayed use of that whole
comparison matches the recorded change. Keep a displayed
untouched comparison unchanged.

Record how much work the teacher supplied. Count only remaining
positions as predictions. Compare with changing every assertion
of the same form with the same integer on the right. Check all
other bytes including unrelated assertions. Report agreement on
these isolated changes separately from a complete historical
file. No new tickets or unseen tasks enter this replay.

### First result with the same saved agent

At `d3a40f45` the [four files](../evaluation/reports/ocelot_native_20261229/comparison-transfer.json)
came to the same result in two checkouts. No changes to the graph
were needed to use both lessons in the same agent.

| Revision | Taught in place | Answer to second lesson | Further exact predictions | Whole file exact |
| --- | ---: | --- | ---: | --- |
| SDK `07c23e71` | 1 | None | 0 | Yes |
| Ozagia `1b73a5da` | 1 | Keep | 0 | No |
| Ozagia `3b4fd4ee` | 1 | Use | 2 | No |
| Ozagia `f76fc1ae` | 1 | Use | 2 | No |

The four initial assertions cost 16 labelled examples, including
the desired values. The instructor answered three questions about
another change. Two authorised a specific second edit. Four
other predictions were exact. The isolated assertions matched in
all four files. Literal substitution also matched three but
changed too much in `1b73a5da`. The teacher's negative answer
mattered. The six taught or approved changes are excluded from
the prediction count. There was no autonomous decision that the
tests needed updating.

Use the prepared inputs above and a fresh output file.

```bash
python -m evaluation.repository_coding.comparison_transfer "$out/private" "$out/transfer.json"
```
