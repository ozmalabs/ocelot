# Teach a change inside a working method

30 December 2026. Start at `75f7b391`.

The [one-example comparison](ocelot-one-sequence.md) saved about
half the teaching text but still required a small demonstration
written specially for the lesson. Can the developer point to a
method they have already edited? Can Ocelot tell which statements
changed, retain that part and find analogues in other methods?

## Plan

```mermaid
flowchart LR
 A[Observe an edited body] --> B[Align its unchanged ends]
 B --> C[Find complete children on both sides]
 C --> D[Check retained groups]
 D --> E[Teach only the selected sequence]
 E --> F[Ask about another body]
 F --> G[Check refusal or learn from consent]
 G --> H[Measure later transfers]
```

* Reuse the graph's comparison of sequences and its grammar
  boundaries. Preserve original source coordinates. Check insertions,
  removals, mixed indentation, identical arguments, competing
  locations and missing groups. Keep this opt-in.
* Repeat the two guided Ozagia changes from a single actual edit in
  the original file. No synthetic class or separate demonstration.
  Exclude the known first edit and any edited site approved by a
  teacher from the remaining predictions.
* Freeze a selection of changed method bodies from the five project
  histories. Compare ordinary recall, reviewable location matches,
  useful questions and subsequent predictions. Hold the remainder
  of the change outside the agent. Count requests to modify
  unaffected bodies separately. Record duplicate history and prior
  exposure, and label replay as development.

## Using the first actual edit

With `--learn-edits --within --unit 'function_definition.body/*'` the
[graph](../scripts/gen_binding_transfer_seed.py) takes the longest
unchanged ends that still allow complete groups on both sides. For
an insertion or deletion it retains an adjacent group. It checks that
the surrounding structure agrees, then uses the same learning and
review path as a [short demonstration](ocelot-one-sequence.md).
`taught_parts` gives the working lines retained as evidence.
Use `--teach-site` to limit instruction when several bodies changed.

Two [Ozagia examples](../evaluation/reports/ocelot_native_20261229/working-ozagia.json)
started with the first changed line in each real file. Both contained
the *same* statements inside different bodies. Initially the graph
asked only about varying parts. Accepting an exact copy as a possible
question found the repeated changes. A new class name was still new
evidence. The graph now asks about that use before generalising again.

| File | First edited line, bytes excluding newline | Other locations selected | Explicit approvals | Further correct edits |
| --- | ---: | ---: | ---: | ---: |
| `test_infra_context.py` | 40 | 5 | 2 | 3 |
| `test_attention.py` | 61 | 1 | 1 | 0 |

We chose `block/*` in both cases. Both files matched. We had already
seen them, and both answers in the second file were supplied or
approved. Ordinary [line practice](ocelot-one-example.md) needed
less guidance on the first file.

## First comparison on different revisions

**Neither view predicted any of the 23 remaining changes.** At
`71788ef8` we compared whole bodies and learning inside them. The
[selection](../evaluation/reports/ocelot_native_20261229/methods-selection.json)
used the latest 2,000 first-parent revisions up to the five pinned
tips. We excluded previously referenced revision IDs, unsuitable
topics and file types, merges and roots. We required one to 128
physical lines added and removed, UTF-8 files up to 192 KiB and
unchanged text outside two to 256 aligned bodies. When multiple
views qualified, we took the one with more changed bodies. We kept
at most one file per revision, dropping duplicate contents and
identical first demonstrations. The [driver](../evaluation/repository_coding/method_history.py)
specifies the grammar fields, order and quotas. Paths and earlier
versions can overlap old studies. These are historical replays.

* Of 79 files, 65 had no further edits, seven had one left and
  seven had another 16 between them. The agent saw the parent,
  a working copy with the first edited body, the path and the
  selected unit. Each view used a fresh agent per file.
* We saved [all proposals](../evaluation/reports/ocelot_native_20261229/methods-first.json)
  before opening the remaining bodies for scoring. In whole-body
  mode the driver can accept a `use` question. For inner changes it
  can confirm all offered locations up to 64 and answer at most
  two successive review questions. Grading rejects the first wrong
  approval and gives no credit for accepted examples.
* Neither view offered even a location on the 14 files with work
  left. Neither asked about a control. The inner view extracted a
  sequence in 77 files, with two missing complete groups. The
  [counts](../evaluation/reports/ocelot_native_20261229/methods-first-grade.json)
  show that more reviews alone would not have helped.

After grading, a diagnostic checked each of the 14 learned input
sequences at all group starts in the other changed bodies. **None
had the same sequence of field kinds**, even ignoring their values
and the nesting rules. Several changes served different purposes.
Others repeated a smaller edit in larger, dissimilar expressions.
The unit of evidence matters.

## Repeat

Use the [study environment](ocelot-native-learning.md#environment-for-the-history-exercises).
The driver compares source bytes in disposable directories and
never executes historical code.

```bash
python -m evaluation.repository_coding.method_history "$study/working-ozagia.json" --guided
python -m evaluation.repository_coding.method_history "$study/methods"
python -m evaluation.repository_coding.method_history "$study/methods" --submit "$study/methods-first.json"
python -m evaluation.repository_coding.method_history "$study/methods" --submit "$study/methods-first.json" \
    --grade "$study/methods-first-grade.json"
```
