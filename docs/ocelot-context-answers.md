# Confirm a familiar change in a new context

29 December 2026. At `2568634f` the graph can remember an identical
change made twice. It can also ask whether a new use with different
neighbours should change. In the [other-file study](ocelot-native-learning.md#protocol-for-one-additional-answer)
the teacher had to type out the required change or mark a protected
line. In four of the five lessons with questions, the remembered
change and the original line would have sufficed as choices.

## Plan before implementation

```mermaid
flowchart LR
    A[Observe two independent edits] --> B[Recall on a different input]
    B --> C[Find the missing or new context]
    C --> D[Offer the remembered result and the original]
    D --> E[Save and reload]
    E --> F[Check the answer against the current evidence]
    F --> G[Teach the choice at just this position]
    G --> H[Preview again]
    G --> I[Reload and test on other files]
```

* Keep the original context and coverage of the question visible.
  Do not offer this shortcut when there is no single remembered
  answer. A partial exception must not silently disappear. Test the
  graph outside code and in both line and syntax modes. Reject stale
  questions or changes to the file, choice type or evidence.
* Repeat the study using the same order and teacher. Supply one of
  the displayed choices or abstain if neither matches the recorded
  outcome. Count the cost of any abstentions. Exclude the entire
  queried file. Compare with supplying the correct line, including
  unaffected files and controls. Check the effect of a mistaken
  confirmation separately. These files have already been inspected.

## What happened

At `409867ac` the graph offers `use` and `keep` for an identical
input seen at separate sites, when the outstanding question concerns
its surroundings. It offers neither for an unbound output. A remembered
change is a real option even if the surrounding code makes it wrong.
Check both the new context and the resulting preview.

The [three-way comparison](../evaluation/reports/ocelot_native_20261229/context-choices.json)
covers 27 changed files with 195 edits and four controls. All five
queried files are excluded. In one lesson neither choice was offered.
That lesson had no further files. All other files were reviewed
after loading the saved state separately.

| Evidence | Complete files | Partial | Correct lines | Wrong lines | Changed controls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Two initial examples | 3 | 1 | 6 | 0 | 0 |
| Type the required line or supply an exception | 14 | 1 | 17 | 0 | 0 |
| Choose the matching response | 14 | 1 | 17 | 0 | 0 |
| Choose the opposite response | 3 | 1 | 6 | 0 | 0 |

Three `use` responses and one `keep` reproduced all 31 previews from
the full-line teacher. Ten of the eleven gains came from the same
Ozma change to test helpers at `621a2768`. The other came from Ozagia
at `ba41b2fc`. We already knew which files to try and which answers
to supply. The opposite responses failed to transfer those eleven
edits. The queried files include deliberately wrong answers in that
condition. Do not infer that giving the wrong answer is safe.

Replaying the 110 teaching files and 783 other files before answering
changed no patches. Questions on four teaching files and 16 others
now display choices. The results here use the later, more restrictive
context rules. See the [earlier changes in coverage](ocelot-native-learning.md#recall-context-and-one-answer).

## Repeat the comparison

Follow the [history setup](ocelot-native-learning.md#environment-for-the-history-exercises).
Regenerate `other_paths` submissions with the current graph, including
their questions. Point `$inputs` to the teaching files and `$other`
to those submissions. All three conditions use the same order.

```bash
trial=evaluation.repository_coding.one_answer
out=$(mktemp -d)
python -m "$trial" "$inputs" "$other" --output "$out/full"
for teacher in matching opposite
do
    python -m "$trial" "$inputs" "$other" --reviewer "$teacher" --output "$out/$teacher"
done
for condition in full matching opposite
do
    python -m "$trial" "$inputs" "$other" --output "$out/$condition" --grade
done
```
