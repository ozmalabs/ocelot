# Which edits fix a failing check?

30 December 2026, Melbourne. Start at `d5e5010e`.

The [function experiment](ocelot-edit-examples.md#results)
did not cover any changed function in the sample. An existing
suite can exercise a larger piece of software. Can a test
identify where to use a lesson in a different language?

## Plan

```mermaid
flowchart TD
 A[Give the agent one lesson and one source file] --> B[Find supported changes]
 C[Check the original with a trusted observer] --> D{Any failures}
 D -->|No| E[Leave the source alone]
 D -->|Yes| F[Ask for every eligible single change]
 B --> F
 F --> G[Measure the requested versions independently]
 G --> H{How many versions pass every check}
 H -->|One| I[Verify the selected bytes against the observations]
 H -->|Several| J[Show ambiguity without selecting a winner]
 H -->|None| K{Have pairs been tried}
 K -->|No| L[Ask for all pairs within budget]
 L --> G
 K -->|Yes| M[No demonstrated repair]
 I --> N[Preview and run independent checks]
```

Use the smallest successful set. Never combine individual successes
without testing the combination. Check each version against the
original, including all previously passing controls. Reject missing
or different suites, mismatched names or files, stale evidence and
partial batches. Set a bound before trying any edits. The graph
chooses all versions to measure and interprets the results. An
observer can run tests only when supplied by the caller. Normal
previews continue to run no repository code.

## First case

The [Studio exercise](../evaluation/repository_coding/guided_studio.py)
used eight lessons and ten supplied positions to reproduce
`graph/studio/studio.mjs` from OzmaStudio `ad76155c`. Keep seven
lessons and their eight positions, including the guard on pointer
down. Apply those first. Reuse the last lesson, two examples of
adding a guard to a callback, with **no positions for it**.

An unaddressed query returned nine sites and no patch. Asking
for each separately revealed that four lacked the assignment
context shared by both examples. Five could actually be changed.
Two insertions are needed. On this partial implementation, test
the effect of releasing or cancelling a drag with the wrong
pointer. Protect the original pointer and check both successful
and stray events. Keep the original browser suite out of selection.

Check the resulting file byte for byte and run Studio's browser
and unit tests separately. Record the number of test runs, any
human information and the behaviour of the smaller alternatives.
Compare against choosing all offered sites. This is a guided
replay of a known solution. None of the remaining seven operations
count as independent successes.

## Result

At `b7fb422c` only one of 15 versions passed all eleven checks.
Ocelot chose lines 922 and 933. It repaired all six failures
and kept five passing checks. The combined file matched the
recorded implementation byte for byte. The
[broad change](../evaluation/reports/ocelot_native_20261229/studio-placements.json)
failed eight checks. Loading another saved session reproduced the
tested versions, their outcomes and the selected bytes.

| What the observer ran | Versions | All checks passed |
| --- | ---: | ---: |
| Original partial implementation | 1 | 0 |
| One guard | 5 | 0 |
| Two guards | 10 | 1 |
| All five guards, measured afterwards | 1 | 0 |

The [observer](../evaluation/repository_coding/studio_placements.py)
uses a small Node harness around the pointer handlers. It tests
ownership, repeated presses and idle, matching and unrelated
pointer events on release, cancellation and capture loss. It
does not execute the entire application. A person chose these
checks after studying the issue and taught all eight edits.

Studio's separate checks rejected the original unmodified
implementation. The selected file passed the five standard browser
checks and their WebGL variants, the second press control and
141 unit tests with five skips. The first browser attempt timed
out interacting with a checkbox. The same suite passed on rerun.
Removing either the extra capture handler or the second press
guard broke a separate control. This is evidence for the two
placements on one inspected task. It leaves open whether the
agent can choose the lessons and the order of changes itself.

## Try a trusted suite

Use Linux with `bwrap` and the [practice dependencies](ocelot-coding-ability.md#learn-from-a-working-edit).
Use only code and tests you trust. Start with the saved lesson
from [the function example](ocelot-edit-examples.md#try-a-function-example)
in the same shell. Create a separate source and test file.

```bash
cat > "$work/repo/fees.py" <<'PY'
def rush(): return 3
def standard(): return 3
def holiday(): return 3
PY
cat > "$work/test_fees.py" <<'PY'
import unittest
import fees

class Prices(unittest.TestCase):
    def test_rush(self): self.assertEqual(fees.rush(), 6)
    def test_standard(self): self.assertEqual(fees.standard(), 3)
    def test_holiday(self): self.assertEqual(fees.holiday(), 6)
PY
python -m scripts.ocelot_code --root "$work/repo" --file fees.py \
    --load-session "$work/taught" --save-session "$work/fees" \
    --ask-edit 'swap 3 for 6' --test-edits "$work/test_fees.py" --explain
```

Expect a preview changing `rush` and `holiday`. The working file
stays unchanged. There are six trials, three individual edits and
three pairs, in addition to the original run. Add `--json` for
the full record. To try one saved lesson without words, use
`--recall-edits ID` in place of `--ask-edit`.

## Bounds and trust

* [The graph](../scripts/practice_placements.py) requests at most
  ten single edits and 45 pairs. A single winner ends the search.
  If several single edits pass it reports the tie. It tries pairs
  only if all single edits failed. It cannot guarantee that a
  passing version satisfies any requirement outside the checks.
* [The adapter](../domains/practice_checks.py) stages one source
  file and explicit Python unittest files. Each run must report
  one to 128 distinct checks. Ordinary previews run no tests.
  The API accepts a trusted `checker(path, text)` returning
  [one observation](ocelot-check-feedback.md#record-a-check) per
  request. A digest ties a report to a version. A caller can
  still supply false measurements.
* The graph checks the version, names, suite and teaching evidence
  before using a full batch. It checks the rendered digest again
  and honours prior counterexamples. It stores the selected
  comparison with the session. A pass gives no authority to apply
  a patch or skip checks on another file.
* [Regression cases](../tests/test_practice_placements_migrated.py)
  include a pair that breaks a control, an interrupted run, changed
  evidence, missing rules and both entry points after a restart.

## Replay

Using a trusted checkout and the [Studio test environment](ocelot-coding-transfer.md#m-check-whether-the-instructions-affect-the-result),
run from Ocelot. Omitting `--browser` still runs the Node observer.

```bash
python -m evaluation.repository_coding.studio_placements \
    ../ozmastudio "$work/placements.json" --browser
```

[Omit the positions on the other steps](ocelot-studio-without-positions.md#result)
to compare a behavioural match with reproducing every byte.

## One lesson across files

30 December 2026. [Madeiral and Durieux](https://arxiv.org/abs/2104.02386)
study how developers repeat a change in different parts of a fix.
[RealisticEditBench](https://realisticeditbench.github.io/) uses prior
edits and project tests to evaluate the next change. Try a small
question here. Once a person has taught Ocelot a change, can it
locate the right pair in several files with no target positions?

Freeze the first example at `972ee297`. Two functions that multiply
by three become functions that multiply by six. Supply just the
lesson, three Python files and four tests after a restart.
`write.encode` must double its result, `read.length` must agree with
it and `old.encode` must retain its behaviour. A fourth check only
uses `read.label` at zero. All four functions start with the same
body. Without a suite the preview changed all four. The command
for checking a preview accepted only one file. The corresponding
adapter raised a value error with three.

```mermaid
flowchart LR
 A[Freeze original files and checks] --> B[Request single edits across files]
 B --> C[Measure each whole snapshot]
 C --> D[If none pass try every pair]
 D --> E[Require one passing pair]
 E --> F[Check the full preview against the measurements]
 F --> G[Ask about indistinguishable sites]
 F --> H[Reload and try conflicting evidence]
```

The expected preview changes just the writer and the reader.
Check a pair that helps only together, controls in other files,
two passing choices, a changed file, a missing result and stale
evidence. Keep the existing budget of ten single changes and 45
pairs over the **entire** input. Each trial must account for every
file, even when only one changes. Retain the single-file contract
for sequences and observations.

On the [three-file example](../tests/test_practice_files_migrated.py)
the first four edits failed. Of six pairs only the writer with the
reader passed. The graph flagged `read.label` and asked about −1.
After a restart a conflicting check blocked the same preview.

Repeat `--file` for each module to include. The
[trusted test option](#try-a-trusted-suite) stages only these files
and the explicitly supplied tests. Paths are relative to the import
root. `--explain` includes paths for indistinguishable sites. Only
the single-file path reports direct caller coverage. A programmatic
observer can instead pass `check_files` to `preview_working_files`.
It receives a new mapping from path to full text for each version
and returns a [report](ocelot-check-feedback.md#record-a-check)
with every source digest. See the test above for both interfaces.

### Historical comparison

One repeated substitution in OzmaOS `fdcdb357` on 10 December
raised `REPORT_VERSION` from 1 to 2 in two scripts. A third script
kept 1. We inspected all three before the following exercise. The
parent is `3884c1a1`. The change includes other work. This is a
guided replay of just the version step.

Teach two assignments, `FORMAT = 1` and `LEVEL = 1`, changing each
integer to 2. Supply `integer` as the syntax unit. Save and reload,
then give the graph the three files with no positions. Preserve
the first response under each condition.

1. On the original parent compare an unchecked preview with a
   trusted suite requiring version 2 for the kernel and lifecycle
   reports and version 1 for the appliance. These three expectations
   give the intended values and module names. Compare with just the
   version edits and separately with the complete upstream files.
2. Supply the other edits and leave the two versions at 1. Run the
   three original upstream test modules, then add the three version
   checks. Compare the full files and record the checks again on the
   resulting source. Do not run a VM.
3. Repeat on the completed files. Passing checks should stop the
   search. Check that changing the lesson or removing placement
   prevents a checked solution. Keep any failure in view.

### What the checks missed

At `bd4d9f4b` the graph selected exactly the two intended edits from
the original files and three explicit version checks. Without the
checks it changed all three versions. The selected patch left
**eleven other upstream failures** on the parent. This lesson cannot
perform the rest of the commit.

The [first run](../evaluation/reports/ocelot_native_20261229/report-versions-first.json)
omitted resources needed by the appliance tests. Four tests failed
even on the complete upstream files. We repeated the upstream
tests under their original paths. Supplying the [seven files
they read](../evaluation/repository_coding/report_versions.py)
raised the result on the reference from 12/16 to 16/16. We
used the same committed files for every measurement below.

| Starting point | Checks for selection | What changed | Passed on all 19 |
| --- | --- | --- | ---: |
| Parent | None | All three | 7 |
| Parent | Three version expectations | Kernel and VM | 8 |
| Other edits supplied | 16 upstream | Kernel | 18 |
| Other edits supplied | Upstream and three versions | Kernel and VM | 19 |
| Complete | Upstream and three versions | Nothing | 19 |
| Other edits supplied | Upstream and VM version only | Kernel and VM | 19 |

The [results](../evaluation/reports/ocelot_native_20261229/report-versions.json)
preserve the complete comparison. Without the rule that checks
the placements the batch could not finish. The three version
expectations are also part of the final 19. These checks overlap.

The VM fixture read the version from the module itself. The
16 upstream tests accepted a partial change. Ocelot reported
both omitted locations, including the one that really should
stay unchanged. In the last row we added just the VM check
after seeing the first results. That was enough to recover all
three files byte for byte and leave a warning only on the
unchanged appliance version.

Repeat with the [project replays](ocelot-integration-review.md#repeat-the-five-checks)
or supply a trusted OzmaOS history directly.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.report_versions ../ozmaos "$out/versions.json" --check
cmp "$out/versions.json" evaluation/reports/ocelot_native_20261229/report-versions.json
```

### Confirm one real change with tests

Starting at `81e0bdc8`, show only the version edit in the kernel
file of the parent as one demonstration. Load the lesson on the
other two parent files. With `--unit integer` Ocelot offered the VM
constant as a second example. Its question also listed six other
occurrences. Answering `use` proposed both the VM and the appliance
change. The second change is wrong. A **separate** checked recall
with just the VM check corrected this. Without a grammar unit the
line lesson proposed just the VM change and asked about the
appliance. The automatic syntax choice needed clarification.

Can the instructor approve that second example and check its
consequences before receiving a patch or saving a lesson?

```mermaid
flowchart LR
 A[Open the saved question privately] --> B[Validate use on the same files]
 B --> C[Predict from both examples]
 C --> D[Measure singles then pairs if needed]
 D --> E{Unique pass containing the approved edit}
 E -->|Yes| F[Verify preview and comparison before saving]
 E -->|No| G[Leave the saved question untouched]
```

Require the marked change itself. A passing edit elsewhere is
insufficient. Try both answers in the tests, a tie, an already
satisfied suite, stale teaching, a changed source and a missing
rule. Preserve ordinary confirmation and checked recall as
controls. Never use the tests themselves to approve a second
example.

### Checking a proposed second example

Use a fresh session with binding seed 1.92 or later. Answer a
`trial` question about a second example with `use`. Include the same
working files in the same order. Given a saved question, a trusted
Python unittest file and a new location for the result, run

```bash
python -m scripts.ocelot_code --root "$repo" --load-session "$question" \
  --file scripts/qemu_vm_lifecycle.py --file scripts/core_appliance_image_report.py \
  --answer-edit "$request" use --test-edits "$suite" \
  --save-session "$accepted" --json --explain
```

The [replay](../evaluation/repository_coding/report_versions.py)
creates these inputs with `--learn-edits --unit integer` on the
kernel file and then `--recall-edits` on both remaining files.
Review the displayed edit before answering. This option runs code.
Use only trusted files and tests. Pick one lesson without supplying
target positions. Use ordinary confirmation for `keep`, for
approving a new context or for choosing among sites.

The graph checks the answer against the original question and
learns from it in the private session. It must predict the same
output at that site. The graph compares all single edits first,
then pairs if necessary. A passing version that omits the answer
appears under `checks.tested` but cannot count as a match. Even a
passing pair can contain an unnecessary change if you approve
the wrong example. The checks do not decide what you meant.

Only a unique smallest match can yield a patch. The rendered files
must match the observed ones and `comparison.approved_question`
must name the question. A successful save sets `session_saved` to
`true`. No match, a tie or an already satisfied suite leaves the
original session available and creates no new one. A changed
source or a stale question is an error. Check the result before
using the destination, even when the command exits successfully.

We repeated the exercise on `fdcdb357` with the separate editor
hidden. The [record under `one_example`](../evaluation/reports/ocelot_native_20261229/report-versions.json)
shows one kernel demonstration, one VM approval and one trusted
VM expectation. Ocelot tested two edits and returned only the VM
change. It flagged the appliance as untested by that expectation.
Applying the patch gave **exactly the two version edits** including
the kernel demonstration. Eight of 19 checks passed. The eleven
other failures remained. An opposing suite passed on the appliance
edit alone. Ocelot withheld that patch and the new session. On a
[separate example](../tests/test_practice_files_migrated.py) the
same process taught a call replacement inside a return statement.
A fresh session accepted different words and a new argument list.
