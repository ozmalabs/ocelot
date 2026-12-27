# Checking working-file suggestions after the scope changes

27 December 2026. The [first comparison](ocelot-working-example.md#working-file-results)
exposed three wrong suggestions on files with no further changes.
We used those examples to improve the scope checks. Their replay
cannot tell us how often the updated command will suggest unwanted
changes in other files. This follow-up measures the released command.

## Plan before selection

1. Freeze `547c588e` and the local debug editor with SHA-256
   `a4fabd69ee9b0d74c5cf68fe19677b47cafea014ded64d67a34adcc35275fd06`.
   Use the five [reviewed tips](ocelot-review-continuation-prompt.md)
   and up to 2,000 first-parent commits per project. Apply the existing
   [file and topic filters](ocelot-worked-edit.md#plan-before-inspecting-cases).
   Permit adjacent changed lines this time. Replacements must still
   preserve the line count and indentation at each position.
2. Exclude commit IDs recorded in the Ocelot study at the frozen
   revision. Exclude every parent file digest and first replacement
   pair from the previous 55 files and 75 controls. Keep the earlier
   ordering by digest. First take files with 2–10 changes, then controls
   with exactly one. Select up to 50 of each per project, at most two
   per path in each group. Keep one case per commit. Do not repeat an
   input file or initial pair. Report overlap in file names separately.
3. Save only the parent and first edit as private inputs. Run
   `--repeat-edit` on a separate copy with the first edit already made.
   Use one request, no answers, no target count and no project tests.
   Check agreement with typing the example, patch application, preservation
   of the working line and stability on replay. Keep errors and timeouts.
   No code from sibling histories runs in this check.
4. Seal response digests before grading. Compare additional lines with
   the recorded file using the [previous grading rule](ocelot-worked-edit.md#first-results-on-the-other-38-files).
   Compare against repeating the same stripped line and the shortest
   literal change. Count unwanted suggestions on single-change files
   separately. A disagreement with Git can be useful to a programmer.
   File identity does not establish correctness or time saved.

Files from the same histories can share structure and context. These
are new requests to the editor. This check cannot establish performance
on unfamiliar projects or independent ticket resolution.

## First results

The [selection and responses](../evaluation/reports/ocelot_transfer_20261227/worked/release-seal.json)
were sealed in `4d54333d`. All 62 requests completed. Fourteen of the
28 files with more changes and 28 of the 34 controls used a path seen
in the earlier comparison. The other inputs were different even when
file names recurred.

| Project | Multiple edits | Single edit |
| --- | ---: | ---: |
| Ozagia | 4 | 7 |
| Ozma | 17 | 14 |
| SDK | 0 | 4 |
| OzmaOS | 5 | 9 |
| Studio | 2 | 0 |

On the 28 files, [the editor and the exact-line method](../evaluation/reports/ocelot_transfer_20261227/worked/release-grade.json)
each completed one file, made one wrong proposal and left 26 files
alone. Each made three correct changes out of 57 and one extra change.
Neither completed any of the 18 cases containing adjacent edits. The
shortest literal method completed one file, made five wrong proposals
and left 22 alone. It changed 249 extra lines.

On the 34 controls the editor proposed two extra changes in one file.
Exact-line replacement would have changed eight extra lines in one
file. The shorter literal would have changed 159 lines in five files.
This sample is small and heavily weighted toward Ozma.

* In Ozma `621a2768` the editor simplified the other copy of an
  asynchronous test helper. The entire file matched.
* In Ozma `97bb6f4d` it changed two other assertions correctly but also
  overwrote an earlier assertion. Four methods compared the same text.
  Only three needed the new expectation.
* In SDK `bb7263ba` the original line contained just a closing bracket.
  The editor copied the appended expression onto two unrelated lists.

## Plan after review

```mermaid
flowchart LR
 A[Preserve first answers] --> B[Reject punctuation alone as the source pattern]
 A --> C[Ask about text replacements across functions]
 C --> D[Check each explicitly chosen line against the pattern]
 B --> E[Test the CLI and a saved question on unrelated inputs]
 D --> E
 E --> F[Repeat all three samples and the two earlier scope answers]
```

The objective is to withhold both wrong proposals, preserve the one
complete file and let the developer choose the intended subset of
assertions. Keep the existing edit and all other lines intact. This
replay uses inspected cases. It cannot replace the first results.

## Results after inspection

The native [line editor](../runners/coding/src/operations/worked.rs)
now withholds an edit based on punctuation alone. For a change confined
to string or character literals across functions it asks the developer
to select the matches. A count confirms the entire set. A list of line
numbers selects a subset. The editor checks the syntax at each selected
site and refuses the whole proposal if a site has stopped matching.
It checks the original example too. Ocelot cannot tell if a different
operation with matching syntax has moved to the same line.

This [replay](../evaluation/reports/ocelot_transfer_20261227/worked/release-followup.json)
used the same 62 inputs and all 130 earlier examples and controls. Counts
below exclude the supplied edit and any further guidance.

| Group | Complete before → after | Partial before → after | Wrong before → after | Withheld before → after |
| --- | ---: | ---: | ---: | ---: |
| Earlier development, 17 | 5 → 5 | 2 → 2 | 0 → 0 | 10 → 10 |
| Earlier review, 38 | 5 → 4 | 2 → 2 | 0 → 0 | 31 → 32 |
| Further changes, 28 | 1 → 1 | 0 → 0 | 1 → 0 | 26 → 27 |

Of the 62 additional requests, 60 kept the same status, suggested lines
and patch and file digests. Only the two incorrect proposals changed.
Both now return `needs_clarification` without a patch.

The two sets of controls had 75 and 34 files. On replay the updated
editor proposed no additional changes in either group. A refusal or
an already satisfied pattern counts as withheld. On the 28 files with
additional edits, the lone remaining proposal reproduced one of the
57 additional lines. **The editor still left 27 files unfinished.**
Earlier development answers, all 75 earlier control decisions and the
two earlier [guided answers](ocelot-worked-edit.md#recheck-after-inspecting-the-mistakes)
matched the recorded results.

### The cost of asking

One previously correct proposal now needs confirmation. Both Ozma
changes involved the same four assertions in the same file and
substituted text in opposite directions. This overlap limits what
the later example can establish about new projects.

| Inspected change | Answer after editing one line | Bytes | Other lines changed |
| --- | --- | ---: | --- |
| `a0d3d7be` | `At 4 matches.` | 13 | 1296, 1455, 1576 |
| `97bb6f4d` | `At lines 1296, 1455, 1576.` | 26 | 1455, 1576 |

Both guided proposals matched the corresponding file in Git and made
no further edits on replay. Neither answer counts toward first attempts.
The [workflow tests](../tests/test_repository_worked.py) cover selecting
lines on a saved request and preserving a developer's working edit.
Use the [reproduction commands](../evaluation/repository_coding/transfer/README.md#check-the-revised-scope-questions)
to check the older and current results separately.
