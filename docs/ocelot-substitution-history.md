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
