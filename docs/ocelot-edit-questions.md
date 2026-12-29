# Should a constant travel with the new example?

29 December 2026. Starting graph `013ec2e3`. In the
[rotation check](ocelot-related-examples.md#first-three-argument-transfer),
68 sites remained unfinished. On 47 of them the input differed from
an invariant argument in the examples, with no mismatch in the remaining
fixed fields or layout. Repeating a value can mean that it must be
constant. It can also mean that the examples did not vary that argument.

The [earlier question experiment](ocelot-conditional-functions.md)
compared predictions for different candidate functions on a single
input. Here the alternatives are outputs for a real observed record
in a file. Limit this experiment to named records.

## Plan before the first attempt

```mermaid
flowchart LR
  A[Teach a record edit] --> B[Identify unchanged evidence]
  B --> C[Find a new value at one or more ambiguous positions]
  C --> D[Compare copying the values and keeping the constants]
  D --> E[Ask about one record]
  E --> F[Validate the saved question and source]
  F --> G[Record the chosen example or exception]
  G --> H[Replay the lesson and measure other edits]
```

* Require the same field kinds. Every differing constant must occur
  once on each side of the established rule. Refuse ambiguous bindings
  and respect exclusions, group boundaries and the other scope checks.
  A question alone must never release the edit.
* Favour an example that could resolve the greatest number of similar
  records. Present two outputs and an option to leave the record alone.
  The missing positions are evidence for a question. They do not
  guarantee the effect of the answer.
* Bind each response to the request, the agent, the current lesson and
  the same input. Require fresh evidence after a change. Demonstrate
  after a restart, with a non-code case, a conflicting answer, a
  preserved example and a missing graph rule.
* Revisit all 51 rotations. Only the independent reviewer may see the
  expected output. When a proposed answer is correct, give it for
  exactly one site. Count the teacher's contribution separately.
  Compare complete files on the remaining sites, losses of earlier
  correct edits, additional correct edits, wrong edits and changed
  controls. Keep this development result separate from the original
  three-argument comparison. Test both outcomes on other inputs.


## What one answer transferred

With [the graph at `dcd66c6a`](../scripts/gen_binding_transfer_seed.py),
a named record can raise a choice when a previously fixed field has one
unambiguous source and destination. The question includes two potential
outputs, the original record and the sites whose differing fields are
a subset of the selected ones. No response is chosen by default.
The rule rechecks the saved question and its evidence on the tick
that would record an example or an exception. It then runs induction
again. The CLI requires the original file at the original path and
checks its digest. Questions survive a restart, and a changed lesson
can make a question stale.

For the [development replay](../evaluation/reports/ocelot_native_20261229/edit-carry.json)
of 51 rotations and 51 controls, the initial patches matched the
prior run byte for byte. The teacher could select **carry** at one
site in 18 files. These answers accounted for 18 of the 206 sites.
Ocelot supplied **28 more correct edits at other sites**, bringing
its contribution to 166. No prior correct edit was lost. There were
no wrong edits and all 51 controls were unchanged.

28 files were already complete. Another ten became complete through
transfer after the answer. Four more finished with just the teacher's
last edit. Six were partial and three withheld. This is a constructed
exercise. All 18 answers were the same, so this alone would not
distinguish learning from always copying.

## Test both other answers on the same inputs

Keep the exact same 102 presentations, initial predictions and
questions. Change only the independent teacher's instruction on the
51 rotations. For each argument that was identical in the two
demonstrations, test two alternatives.

* **Fixed** uses that demonstrated value in the rotated destination
  even when the next argument is different.
* **Keep** exempts the entire call whenever any such argument differs.
  Calls satisfying the original constants still require the rotation.

The reviewer selects a response only if its displayed source matches
the required result exactly. Evaluate each answer on an independent
copy of the session. Count lost edits, wrong edits and changed
controls. Report any inability to protect all the affected calls or
to generalise from the answer. These checks measure response to
instruction on the same observations, with no claim of fresh data.


## First comparison and diagnosis

[Fixed](../evaluation/reports/ocelot_native_20261229/edit-fixed.json)
was correct for all 18 questions with the second instruction.
**None** of those edits appeared. Three earlier correct edits
disappeared. In ten files the graph still chose a pair but excluded
the new answer. In eight it could no longer find a supported group.
Grouping by fields that disappear or arrive can break precisely when
a teacher confirms a value should stay fixed in the output.

[Keep](../evaluation/reports/ocelot_native_20261229/edit-keep.json)
was correct for all 18 questions with the third instruction. No
protected call changed. There were now only 149 edits to make, of
which 138 were initially suggested. Two suggestions disappeared
because the new exceptions matched in part. The graph asked for
more information on these sites. Leave that uncertainty visible.

For a development correction, require a positive answer and the
examples it answered to stay together in any new group. The initial
group must still have independent support from the original
demonstrations. Withdrawing evidence must prevent its silent reuse.
Repeat all three instructions against the same inputs and check
ambiguous groups, wrong answers and removal of evidence.


## Replays after inspecting the answers

At `1dc64f41` the [linked examples](../evaluation/reports/ocelot_native_20261229/edit-fixed-linked.json)
restored all 18 fixed answers and transferred to 17 other sites.
Six prior suggestions disappeared. The lesson was treating a value
deliberately dropped by the teacher as a new reason to require common
spelling across the arguments. Graph `a4505ada` accounts for the
specific positions reviewed in the fixed answer. An unexplained
discard still requires its own evidence.

| Instruction | Complete before | Complete after transfer | Last edit from teacher | Partial | Withheld | Other new edits | Lost prior edits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Carry](../evaluation/reports/ocelot_native_20261229/edit-carry-replay.json) | 28 | 38 | 4 | 6 | 3 | 28 | 0 |
| [Fixed](../evaluation/reports/ocelot_native_20261229/edit-fixed-replay.json) | 28 | 38 | 4 | 6 | 3 | 28 | 0 |
| [Keep](../evaluation/reports/ocelot_native_20261229/edit-keep-replay.json) | 35 | 33 | 0 | 2 | 16 | 0 | 2 |

Each row covers the same 51 files with a different desired result.
Each has 18 answers. The complete count after transfer includes
files that were already complete and excludes files with only the
teacher's last edit. A file receiving no patch is withheld, including
controls and cases where the requested result is the original input.
There were no incorrect edits. All 51 conflicting controls still
received no patch under each instruction. The two partial matches
to an exception remain open. These replays measure literal source
changes. No claim is made that a constructed call would type check
or meet an actual requirement.

### Reproduction

Use the [history environment](ocelot-native-learning.md) with
`a4505ada`. Start with a private copy of the original
[rotation exercise](ocelot-related-examples.md#reproduce-the-comparisons)
including the `after` submissions at `1d887052`. Set `original` to
that triples directory. The answer process checks that it can repeat
the first reply, saves and reloads the world and passes the teacher's
choice for one observed site. Only review and grading read the
expected changes. Grading verifies the applied bytes with Git.

```bash
work="$(mktemp -d)"
trial=evaluation.repository_coding.edit_questions
cp -r "$original"/{selection.json,*.rotate,*.conflict,*.held,after} "$work/"
python -m "$trial" ask "$work"
for teacher in carry fixed keep
do
    d="$work/$teacher"
    mkdir "$d"
    cp -r "$work"/{selection.json,*.rotate,*.conflict,*.held,after,ask} "$d/"
    python -m "$trial" review "$d" --teacher "$teacher"
    python -m "$trial" respond "$d"
    python -m "$trial" grade "$d" --teacher "$teacher"
done
```


## Recorded revisions

Replaying the [37 exercises with three examples](ocelot-record-transfers.md#results-of-grouping-the-last-two-examples)
also produced one such question in a conventional syntax view.
The [saved responses](../evaluation/reports/ocelot_native_20261229/edit-recorded.json)
give both ways of selecting the same examples. In Ozma `ce4db163`
the two initial suggestions out of four inserted `flags: 0`. The
teacher chose to preserve the observed offset in the Disconnect
header. This allowed Ocelot to add the field in the Flush header
too. Count one teacher edit and one new transfer. All four header
edits matched. A token view already completed the same four edits
without that answer.

This was a replay after inspection. The exercise covers the chosen
structure literals in `ozma-usb/src/nbd.rs`. The other changes in
the file and commit remain outside it. There were no such questions
in the two-example syntax and terminal views of the 120 mixed
exercises. On the earlier 15 recorded full files a terminal question
in one file concerned its last edit, leaving nothing else to transfer.
Use `scoped_units --third` as in the record comparison to reproduce
the 37 exercises. The `choices` field scores additional answers
separately from their unassisted scores.
