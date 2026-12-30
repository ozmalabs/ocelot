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
