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
