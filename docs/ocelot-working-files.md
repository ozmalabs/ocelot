# Learning across working files

29 December 2026. Begin at `e62e8bce`. The [context exercise](ocelot-context-answers.md)
required a new recall for every path. A human usually sees one group
of related files. Can the same graph ask about a use in one of those
files, incorporate the answer after restart and prepare one reviewable
patch for the group?

```mermaid
flowchart LR
    A[Parse each file separately] --> B[Present one ordered set of observations]
    B --> C[Learn from selected examples]
    C --> D[Check each unedited site]
    D --> E[Ask where contexts differ]
    E --> F[Reload and verify every input]
    F --> G[Record one example at the original site]
    G --> D
    D --> H[Validate each file independently]
    H --> I[Show a single patch]
```

* Use the existing source reader and the same single graph request.
  Preserve per-file indentation, neighbours, line endings, grammar and
  local position. Keep lesson identity stable between one-file and
  several-file requests. Reject additions, omissions, reordered paths,
  changes to any source and incomplete or conflicting evidence when
  answering. A file cannot supply a missing boundary of another file.
* Allow explicit teaching and target sites and exclusions. Test
  unchanged inputs, conflicting answers, several occurrences per
  line, empty files, different path lengths and restarts. Applying
  the preview stays outside the learner.
* On the inspected other-file study concatenate only observations,
  never file contents. Use groups of up to 16 paths in the recorded
  order. Compare proposals to the individual ones before teaching.
  For the four context lessons, load the same initial examples,
  answer one displayed question if possible and verify the previews
  with Git. Report costs and any effect on the controls. Keep the
  instructed occurrence and its file outside the transfer score.
