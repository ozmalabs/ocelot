# Can a lesson locate its own files?

30 December 2026, starting at `1dd1871d`. In the
[argument exercise](ocelot-command-arguments.md) the instructor
already knew all ten remaining filenames. A developer who just
edited two files often wants to know where else the same change fits.

[LASE](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/lase-icse-2013.pdf)
separates finding locations from making edits. The December
[Compose preprint](https://arxiv.org/abs/2612.06202) describes
reviewing recurring changes as groups. Keep those two distinctions
in the measurement. Discovery means identifying files in an explicit
scope from evidence in the current lesson. It does not imply that
a project wants the change everywhere.

## Plan

```mermaid
flowchart LR
 A[Take the same two actual edits] --> B[Show all tracked scripts]
 B --> C[Measure the existing limit and two smaller requests]
 C --> D[Review the complete scope after one restart]
 D --> E[Check filenames, changed lines and complete bytes separately]
 D --> F[Change a file or the scope before approval]
 E --> G[Repeat on different source with a different lesson]
 F --> G
```

* Take every tracked `scripts/*.sh` in OzmaOS at `3884c1a1`.
  There are 23. Apply only the original two demonstrations from
  `fdcdb357`. Include both of those scripts in the search.
  There are ten previously graded files, four other changed scripts
  with larger or different edits and seven that did not change.
  This is a follow-up on inspected history.
* The primary reading is `command/*` with `--within`. First try giving
  all the names to the unchanged CLI. Also use consecutive groups
  of at most 16 names in Git order. Record parse failures and
  every candidate. Count automatic proposals, approved edits and
  changes to untouched scripts separately.
* Give the instructor one choice of the complete displayed group.
  Preserve the response before reading the other historical bodies.
  Report whether a proposed line appears in the historical change
  and whether the complete output matches. Allow for leading spaces
  only in the line comparison. Check syntax without executing a
  script. Repeat the request on the results.
* Use the graph for matching and grouping. Keep source enumeration,
  validation and text rendering at the boundary. Check the original
  approvals against changed inputs, including files with no proposal.
  Do not write to any sibling repository.
