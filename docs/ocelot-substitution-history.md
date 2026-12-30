# When is a short instruction enough for an entire file?

30 December 2026. Freeze Ocelot at `9fa68580`. In the
[call comparison](ocelot-call-history.md) no single request
could explain all the changes in any of the 32 files. Select a
narrower class where the instruction can specify the entire edit.
Compare simple text operations directly.

## Plan

```mermaid
flowchart LR
 A[Two examples per kind of syntax] --> B[Teach and save]
 C[Find files changed by the same substitution throughout] --> D[Set aside the revised file and positions]
 C --> E[Keep the original file and one instruction]
 B --> F[Reload and preview]
 E --> F
 F --> G[Save every response]
 G --> H[Compare the entire file with the recorded revision]
 D --> H
 H --> I[Compare literal and whole word replacements]
 H --> J[Repeat with positions and on the completed file]
```

* Start from the same bounded source inventory and five revisions as
  the call study. Include one path per change, in the existing hash
  order. Require the same grammar leaf kind, old value and new value
  at every changed site. Unchanged text between them must match
  exactly. Use at most 64 disjoint sites. Include single words
  and numbers representable in one instruction. Exclude duplicate
  versions of a file and report previously listed revisions separately.
* Teach from two short artificial demonstrations per language and
  kind. Neither uses the history. Give the kind and both spellings
  in the request. Withhold the answer, positions and count of
  occurrences. The grader applies any patch independently.
* Measure literal global replacement and replacement with word
  boundaries. Count a withheld patch separately from a wrong edit.
  Count every extra proposal on the completed input. Supplying all
  changed addresses is a separate guided replay.
* The target is exact file content. No task asks for the intended
  meaning of an issue or an independent choice of spelling. The
  evaluation never executes sibling code.

## First results

At `05a79c16` the [inventory](../evaluation/reports/ocelot_native_20261229/substitution-selection.json)
found 15 files. All were previously listed. Five were from Ozagia,
four each from Ozma and OzmaOS and two from the SDK. None qualified
in Studio. The graph learned 13 lessons on artificial examples.
The [saved responses](../evaluation/reports/ocelot_native_20261229/substitution-responses.json)
and [file scores](../evaluation/reports/ocelot_native_20261229/substitution-first.json)
give the complete comparison.

| Method | Exact | Different edit | Withheld |
| --- | ---: | ---: | ---: |
| Replace every matching string | 11 | 4 | 0 |
| Require word boundaries | 12 | 3 | 0 |
| Learned instruction | 11 | 0 | 4 |
| Also give every address | 14 | 0 | 1 |

The graph made no changes on the 15 completed inputs. A local
name prevented the remaining SDK edit even with an address.
These files are small in the number of distinct operations.
Seven substitutions changed the contents of a string. This is
a limited reason to prefer an agent over ordinary text editing.

## Can one answer replace a list of addresses?

Three requests needed a choice of locations. Two required every
candidate, four and 19 occurrences respectively. One required
three of five numbers. Always choosing every occurrence would
have made a mistake.

1. Let the graph group proposed changes by enclosing record and
   role. Include all compatible sites as a separate choice.
   Show the affected records. Withhold if the changes overlap
   or an exception is unresolved.
2. Save and reload. Approve a named group for this one version.
   Recompute the same choices and require the same lesson,
   instruction and input. Do not turn the choice into a general
   instruction to change every future match.
3. Try stale and altered requests, incompatible choices, partial
   overlap, a second answer and non-code records. Replay the
   same files. Report when a reviewer can identify the right
   group separately from what the agent chose alone.

## Answer a location question

Load the saved lesson and ask for the edit with `--save-session`.
When there are two to 64 compatible candidates, check each proposed
change in `scope_options.changes`. The graph groups sites by file,
owner and role and includes a choice covering all candidates.
Identical choices collapse. For example, if only the second listed
group is correct, reload that session and use
`--answer-edit REQUEST group-2` on the same files. Replace `REQUEST`
with the displayed request ID. Each choice belongs to one question.
If no group fits, select individual sites on the original request
with `--target-site`.

The [assisted replay](../evaluation/reports/ocelot_native_20261229/substitution-review.json)
used the recorded addresses as a teacher. It accepted a group only
when **every** position matched. The first proposals still matched
11 files. The remaining four had these outcomes.

| File at revision | Candidate group sizes | Selected | Result |
| --- | --- | --- | --- |
| Ozagia `07833689` | 4, 2, 3 | 4 | Exact |
| Ozma `21b83239` | 19, 2, 15 | 19 | Exact |
| Ozagia `ef05cadc` | 5, 3 | 3 | Exact |
| SDK `bd867c96` | None | None | Withheld |

For the three files that needed locations this replaced typing
26 addresses with three decisions. It still required inspecting
28 candidate changes. We have no measured time saving. No repeat
request on the three finished files proposed another change.
The answer authorizes one preview. It leaves the original lesson
intact. The [command test](../tests/test_code_practice_migrated.py)
runs the request, answer and another request in separate processes.

## Repeat the comparison

Use the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises)
with all five repositories. The first three commands also run at
`05a79c16`. Use the later version for the review.

```bash
out="$(mktemp -d)"
folder="$out/files"
python -m evaluation.repository_coding.substitution_history "$folder" --prepare ..
python -m evaluation.repository_coding.substitution_history "$folder" --run initial
python -m evaluation.repository_coding.substitution_history "$folder" --grade initial
python -m evaluation.repository_coding.substitution_history "$folder" --review "$out/review.json"
```

## Two substitutions in one request

30 December 2026. Freeze the graph at `645b1747` before selecting
the next set. The [four-file exercise](ocelot-combining-evidence.md)
needed tests written specifically for the change. Try a weaker
instruction on a wider sample without hand-picking a lesson or
location for any one revision.

```mermaid
flowchart TD
 A[Select complete files with two substitutions] --> B[Keep the two triples of kind and spellings]
 B --> C[One count check for each substitution]
 B --> D[Also supply parent syntax kinds and counts]
 E[Teach from short examples and save] --> F[Reload for each request]
 C --> F
 D --> F
 F --> G[Save all first responses and comparison results]
 G --> H[Open the revised files and check exact bytes]
 H --> I[Repeat on completed inputs and examine errors]
```

1. Repeat the bounded five-history selection above for Python and
   JavaScript. Select exactly two distinct triples with the same
   64-site total limit and four distinct old and new spellings.
   Keep the first eligible file per revision in the existing hash
   order. Exclude repeat versions. Count earlier mentions as of
   `645b1747`. Earlier inspections of these histories can overlap
   even with previously unlisted revisions.
2. Sort the two instructions by kind and spelling. Give both
   triples and the original file, with no line numbers. Teach two
   short examples per kind. Compare the two explicit steps with
   one phrase taught on two complete rehearsals per pair of kinds.
   Use the same graph revision for all trials. Preserve refusals,
   ambiguity and unsupported cases in the totals.
3. In the first condition, a check for each requested change
   requires one fewer old leaf and one more new leaf of that kind.
   Use at least one as the threshold, without revealing how many
   changed. In a separate guided condition, supply the immediate
   syntax parent kinds of the changes and the requested count
   for each kind of parent. One check per instruction and parent
   kind requires the corresponding decrease and increase.
   These are **counts**, not tests of program behaviour. The
   guided condition discloses information from the reference.
4. Compare simultaneous whole-word replacements, replacements
   of every matching leaf of the requested kind, and the same
   operation restricted to supplied parent kinds. Freeze all
   predictions before grading with the revised files. Count
   extra proposals on completed inputs using the original
   requirements. Measure exact files, different files, withheld
   patches, questions and how many versions were checked.
   No sibling code runs. No change to the graph follows from
   inspecting the answers in this comparison.

### Changes inside larger commits

The initial [selection](../evaluation/reports/ocelot_native_20261229/two-substitutions.json)
found just one eligible file, in a previously listed revision.
Both prediction batches are saved. Keep that comparison. Before
opening its answer, declare a second selection.

Use the same histories, filters, teaching and checks. Exclude
the first selection. Take the first eligible path per revision
in the existing order. In each Git hunk with equal nonzero numbers
of removed and added lines, align old and new lines by offset.
Keep a line pair only if it is completely accounted for by
substituting eligible leaves of the same kinds. Choose the
first two substitutions in source order with four distinct
spellings. Restore the old tokens at every such changed site
for these two triples, leaving all other parts of the **revised**
file in place. Require the same two-triple alignment against
the full revision as in the first selection. Reject a case if
this produces the original file. Keep counts of selected sites,
lines and other changed lines. Use the same whole-file scoring,
including repeat requests. This condition tells us whether the
graph can finish a partly completed edit when someone supplies
the surrounding changes. It does not measure making those changes.

### First comparison at `3edc72c7`

The whole-file match was Ozagia `4c86d217`. The learned phrase,
two explicit steps, whole-word replacement and syntax replacement
all got that file right. Six measurements for each learned request.
No new patch on the answer.

The [partial-file results](../evaluation/reports/ocelot_native_20261229/two-substitutions-partial.json)
cover 19 more files, 18 Python and one JavaScript. Eleven were
from Ozma, six from Ozagia, one from the SDK and one from Studio.
No OzmaOS file qualified. There were 622 added and 251 removed
lines across the 19 file diffs. We withheld 66 token changes on
45 lines. Only 30 of those lines were withheld in full.

| Method on the partly completed files | Exact | Different | Withheld | Changed a completed input |
| --- | ---: | ---: | ---: | ---: |
| Whole words | 9 | 10 | 0 | 10 |
| All leaves of the requested kind | 9 | 10 | 0 | 10 |
| Explicit steps or one learned phrase | 1 | 3 | 15 | 0 |
| All matching leaves within the supplied parent kinds | 11 | 8 | 0 | 8 |
| Explicit steps or phrase with counts by parent kind | 2 | 2 | 15 | 0 |

The two learned methods agree case by case. Each used 122
measurements per condition, excluding repeat requests. Training
the phrases took four examples per pair of different kinds
shared across the vocabulary, then two complete rehearsals per
pair of kinds. We trained all twenty pairs across the two languages,
taking 240 rehearsal measurements. This only tested a known form
of words. It did not test independently interpreting an issue.

Seventeen revisions had been listed previously. For the other two,
the initial previews were both withheld. The counts let Ocelot
recover the SDK file and ask about two other locations there.
It withheld the Ozagia preview. Replacing every word got both
wrong. Restricting syntax replacements to the supplied parent
kinds got the SDK file right too. Overall, the simple operations
recovered more files and made more wrong changes. Nothing here
establishes that the proposals would pass the projects' tests.

### Follow-up on distinct edits on the same line

All three initial wrong previews needed two changes on one line.
On `c34dd29` and `db8c7a5`, treating the whole line as occupied
removed the intended pair from consideration. This left a wrong
pair as the only passing choice. On `4f8662f`, two substitutions
were needed on one line and a third on another. Four additional
requests stopped at overlapping lines.

Keep the original scores intact. Start a separate experiment with
the [source ranges](../domains/code_practice.py) the syntax reader
already measures. They refer to the original text. Require full
non-overlapping grammar units on one line. Keep the original
line-level treatment where those ranges are unavailable. A common
prefix or suffix is insufficient evidence to split a token. The
graph must decide whether to request a combined check. The source
adapter should only verify and splice the requested fragments.

Test variable-length replacements in both orders, Unicode, identical
lines, true overlaps, partial measurements, inactive rules, repeated
locations and feedback. In particular, adding an eligible pair can
turn a seemingly unique success into ambiguity. Re-run all frozen
inputs with identical checks and report each gained or lost answer.
All of these cases now count as exposed.

### What better source observations changed

At `c1561cc1` the adapter gives the existing graph interval rule
byte ranges on the original source. When the reader has measured
a complete syntax unit within one line, the splice uses that
unit, including any shared prefix and suffix. For a line edit
without a measured unit it uses the full lines. Old receipts
used line numbers throughout a request. Regenerating the graph
seed produced identical bytes.

In one replay the evaluation harness expected the last two
measurements to be identical. Version seven passed, two more
versions were tested, then version ten repeated number seven.
The harness now checks the final passing snapshot against its
unique earlier measurement anywhere in the batch. The file
hashes and the complete reports must agree.

| On the same 19 files | Exact before → after | Different before → after | Withheld before → after | Measurements |
| --- | ---: | ---: | ---: | ---: |
| Two steps or phrase | 1 → 4 | 3 → 0 | 15 → 15 | 122 → 133 |
| With counts by parent kind | 2 → 6 | 2 → 0 | 15 → 13 | 122 → 135 |

In the [follow-up](../evaluation/reports/ocelot_native_20261229/two-substitutions-ranges.json)
the three wrong proposals became ties. `2bd84ea`, `57027af` and
`d58880a` went from overlap to the correct answer. Extra counts
also recovered `4d41578`. No correct proposal was lost. No
completed file changed. The unlisted revisions, whole-file
scores and simple replacements were unchanged. Every gain
was on exposed work.

To reproduce either comparison use a disposable checkout of
`3edc72c7` or `c1561cc1` in the
[evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises).
All file content stays in the private experiment directory.
A SHA-256 digest pins each selection and response batch.

```bash
experiment="$(mktemp -d)"
run_history() { python -m evaluation.repository_coding.two_substitutions "$@"; }
run_history "$experiment/whole" --prepare ..
run_history "$experiment/partial" --prepare .. --exclude "$experiment/whole"
for study in whole partial; do
  for condition in first guided; do
    run_history "$experiment/$study" --predict "$condition"
  done
  run_history "$experiment/$study" --grade
done
```

## Asking about different passing changes

Start with the ten ties in the short-instruction condition at
`c1561cc1`. A tie can occur because different actions satisfy
the same checks. What one fact could an instructor give?

1. Ask which location should be changed. For each location
   that distinguishes some passing groups, show how many include
   it. Exclude locations shared by every possibility. Make no
   patch while there is a tie.
2. Let the instructor repeat the request with one or more
   `--target-site` arguments. With multiple files include the exact
   repository-relative path. Count lines and UTF-8 bytes from
   one. Compare the same alternatives and require all specified
   positions in the winning version. Reject a failed version,
   an unknown site or a remaining tie. Recheck the answer on
   confirmation. Do not generalise from a one-off selection.
3. Record all initial questions before consulting the answer.
   Offer the first differentiating position in source order
   present in the recorded edit. Count any extra changes, missed
   changes and cases in which one answer cannot establish a
   unique version. Separately supply every changed position
   where there are at most six. These are guided trials on
   the same historical inputs.

### When one answer was enough

At `74e5a21b`, use `--explain` with `--test-edits` on a learned
joint instruction or two explicit steps with `--check-together`.
In the [isolated example](../evaluation/repository_coding/check_runtime.sh)
the supplied check uses the larger of two identical values on
one line. Two versions pass. Both change the first argument.
The graph asks about the second and third arguments, at `1:16` and
`1:20`. A repeat with `--target-site 1` still gives no patch.
A repeat with `--target-site 1:20` changes the first and third
arguments. All source files remain untouched.

Use `--target-site shop/rate.py:1:5` for an address in a request
covering several files. Supply up to six distinct addresses on the
current sources. The graph checks the whole batch again, including
the alternatives you excluded. The answer cannot replace the final
check, suppress evidence that fewer changes suffice, override a
rejected review or teach a new routine. A session saved before the
graph understood this option needs fresh teaching to use it.

The [replay](../evaluation/reports/ocelot_native_20261229/placement-questions.json)
compares the same 19 files with the same learned phrases. A new
question left all 38 initial decisions and measurement histories
unchanged. The [driver](../evaluation/repository_coding/placement_questions.py)
records all the questions before reading the intended locations.
We hid the finished inputs for this phase, and the counts for
the short requests. Both conditions start from fresh loads and
use the same training as before. These are assisted replays on
known inputs.

| Checks | Help on ties | Exact files out of 19 | Incomplete patch | Withheld | Locations supplied | Extra measurements |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| At least one of each substitution | None | 4 | 0 | 15 | 0 | 0 |
| Same | First distinguishing site in the intended edit | 10 | 2 | 7 | 9 | 96 |
| Same | Every intended site if at most six | 10 | 0 | 9 | 22 | 84 |
| Counts by immediate syntax parent | None | 6 | 0 | 13 | 0 | 0 |
| Same | First distinguishing site | 10 | 0 | 9 | 4 | 34 |
| Same | Every intended site if at most six | 10 | 0 | 9 | 8 | 34 |

Extra measurements exclude checking completed files. No repeated
answer changed one. Both previously unlisted revisions, Ozagia
`75d39910` and SDK `822b73bf`, matched with one location each on
the short requests. The SDK file already matched with counts.

**A required location does not specify how many other sites
matter.** Of ten short requests with ties, one had no intended
location among the offered choices. In another, a truthful answer
left a tie. Six gave an exact file and two gave an incomplete one.
Ozagia `3b4fd4ee` needed eleven edits. The answer picked a version
with only two. Ozma `4f8662fd` needed three edits and got two.
Neither added a spurious change. Both passed the supplied checks.
The counts ruled out both incomplete versions but the graph
couldn't recover the full edit from those counts.

To repeat this measurement at `509e31c5`, use the frozen selection
and earlier predictions in `$experiment/partial` from the preceding
exercise. The new run starts without the completed files.

```bash
questions="$experiment/questions"
mkdir "$questions"
cp -r "$experiment/partial/"{inputs,selection.json} "$questions/"
run_questions() { python -m evaluation.repository_coding.placement_questions "$questions" "$@"; }
run_questions --ask first
cp -r "$experiment/partial/counts" "$questions/"
run_questions --ask guided
run_questions --answer "$experiment/partial"
```

## A result that may already be present

Start at `ecd7090b`. Three of the 19 requests stop at
`review_scope`. In each case the graph identified a possible
result elsewhere in the source. It gave no candidate address to
the instructor when the request used checks. Confirming that one
other occurrence also needs to change should allow a measurement.

1. Retain the proposed address and locations of possible results
   in the checked question. Continue to withhold the patch.
2. For a joint request only, allow the exact original file, line
   and UTF-8 byte of one unambiguous syntax unit to unlock a test.
   A whole line, an address of a possible result or an address
   from the other lesson is insufficient. Keep all the original
   safeguards for overlap, scope, local bindings and disagreements.
3. Check successful and failing measurements, two questions in
   sequence, reload and already completed files. Use the
   original 19 inputs. Simulate an instructor answering one
   question at a time, giving an address only when the revision
   changes it. Compare the same replay without these answers.

### A confirmed location and a misleading success

At `fcb5eb17`, confirming `21:31` for Ozma `32586802` recovered
the intended file in six fresh measurements. Confirming `123:1`
for Ozagia `c87561cb` reached the limit on alternatives after
three. Confirming `67:26` for Studio `a0851648` exposed a problem
with both the lesson and the check.

The requests specified two substitutions. The instructor identified
the method, but the graph excluded the receiver at `67:19` because
`self` was already bound in the function. Replacing `native` at a
different location, on line 91, also passed the occurrence counts
and the syntax check. That left `native.render` on line 67 and
introduced `self.renderer` on line 91. Neither was intended.
The check compared quantities and never established that the
receiver and the method were on the same call.

At `0c9d3b30` the graph retains the protected locations in a
joint review. It withholds the alternative until the instructor
identifies an eligible occurrence of that step. An address cannot
override the local binding. The simulated instructor therefore
gave no answer for Studio. This also withheld an unresolved
request in Ozagia `2bab3929` earlier in the process.

| Instruction and checks | Help | Exact out of 19 | Incomplete | Withheld | Addresses | Measurements |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Short | None | 4 | 0 | 15 | 0 | 118 |
| Short | One location per tie or review, when available | 11 | 2 | 6 | 11 | 223 |
| Counts by immediate syntax parent | None | 7 | 0 | 12 | 0 | 126 |
| Counts by immediate syntax parent | Same help | 13 | 0 | 6 | 7 | 183 |

The additional exact file over `ecd7090b` was Ozma `32586802`.
The two incomplete short requests remain. These are 66 changes
on 45 lines in partly completed files. Both the intended addresses
and the counts come from the answers. No completed file received
a second patch. Repeat the two command blocks above at `0c9d3b30`.
The partial grade and answers have SHA-256 digests
`1a3901deabeaf8d1dc9f5603eac61d708ff408bc780b8808e071cdd5c9dc52a0`
and `8ab59ecd71d049ca83059b91b00e30c7864db25c45039b603523f65f3565a8ef`.

### Can the graph learn where the new value comes from?

Teach the relationship in two ordinary edits using different
names and settings. The desired receiver occurs in the arguments.
A lesson about the whole call can copy it from there without
introducing an arbitrary local name. Compare to a lesson about
just the two names. Then remove the teacher's choice of unit.

1. Keep the word coverage required for an instruction. For an
   equally well described change, prefer an observation that
   exposes an unchanged source of a newly repeated value. Check
   narrow changes and ambiguous sources in unrelated programs.
2. Save, reload and ask using new names. Withhold the answer if
   the examples disagree or the requested context is unsupported.
3. On the exposed Studio example, supply the other fourteen
   inserted lines, check the complete file against the revision
   and ask again. Run the upstream tests and separately observe
   which renderer receives the snapshot and camera.

### Two demonstrations and a question after one

[Selecting the source of the copy](ocelot-teaching-scope.md#the-studio-receiver)
recovered the Studio line with two different teaching examples and
no address or grammar name. The checks for injected rendering
distinguish this version from the given file.

Try a single teaching example in an assignment. At the first
request on another assignment the trial question still suggested
`device.render(snapshot, self.camera)`. It carried over the
teacher's name. Even a wrong suggestion could become evidence
if the reviewer casually answered yes.

1. Use the original location of each repeated field in the
   question. Require an unambiguous source and a corresponding
   role on the new input. Preserve explicit words, binding
   safeguards and the opportunity to decline.
2. Check a different kind of record, save and reload between
   turns, change the context and make two sources possible.
   Confirm that the first question cannot serve as evidence.
3. Return to the same Studio file. Examine both answers and try
   a third request after accepting the right example.

At `5350dfa6` the assignment alone is enough to ask the right
[question](ocelot-confirm-an-instruction.md#where-a-new-value-can-come-from).
The [replay](../evaluation/reports/ocelot_native_20261229/studio-receiver.json)
uses fresh processes for teaching, asking, declining, accepting
and reusing. The approved edit matched the two-demonstration
result byte for byte. With two possible sources for one value the
graph withholds the trial. A later lesson can still use the common
value when both sources agree across the examples and the new
input.
