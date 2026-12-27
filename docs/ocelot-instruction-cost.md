# What information does Ocelot need on a new change?

27 December 2026. Two repositories advanced again. We saw the tips,
counts and absence of merges before designing this experiment. We
have yet to open the new subjects, file names, patches or tests.
Use the [previous survey](ocelot-fresh-siblings.md#freeze-and-order)
and [the eight first answers](ocelot-other-files.md#first-answers)
as separate comparisons. Do not reopen or regrade them.

## Plan

[SWE-RPG](https://arxiv.org/abs/2608.09072) separates recovering the
requirements and making a plan from producing an executable patch.
[SWE-Together](https://arxiv.org/abs/2606.29957) studies requests
that evolve during actual coding sessions. In this local experiment
a Git subject is a weak starting instruction. Measure what information
the editor still needs, how much arrives through follow-up instructions,
and what the resulting code does. A historical replay cannot measure
how long a developer would take.

| Project | Exclusive start | Inclusive end | Changes |
| --- | --- | --- | ---: |
| SDK | `1b7fbe3f` | `7421a910` | 40 |
| Studio | `d95aa38a` | `ad76155c` | 1 |

OzmaOS, Ozma and Ozagia had no further commits on the remote main
branch. Freeze the editor at `1bf45bf5422f27e6dd9ebf1d85bfb59b75e3867a`.
The local binary has SHA-256
`6e95ad76952ff04ed8eb4d68234afb7f867cbec45ad1b3697c035e23ea93b663`.

```mermaid
flowchart TD
  A[Freeze ranges and editor] --> B[Seal 41 subject-only answers]
  B --> C[Measure lead ranks and inspect changed file names]
  C --> D[Select small changes with separate tests]
  D --> E[Try a request from the parent and requirements]
  E --> F[Open reference and identify missing information]
  F --> G[Develop and test a reusable operation]
  G --> H[Repeat earlier checks and measure the cost of guidance]
```

1. Reuse the [collection](../evaluation/repository_coding/transfer/updates.py)
   and [review](../evaluation/repository_coding/transfer/update_review.py)
   with the next ranges. Use one empty session per ordinary subject,
   the parent corpus, the existing exclusions and a 300-second limit.
   Retain exclusions and failures. Seal answer digests before inspecting
   the files changed. Count any affected parent path and any affected
   production path at ranks one and ten. Check any proposed patch.
2. Keep the previous deterministic selection. For each project take
   its newest eligible change with one or two modified production files,
   up to 64 added and removed lines combined and at least one changed
   test or conformance file. Report empty selections. Keep work outside
   this subset separate. Only pursue ordinary coding tasks.
3. Before inspecting the selected production changes, use the subject,
   parent, and relevant checks or public requirements to write one
   request per eligible task. Limit extra text to 1,024 UTF-8 bytes.
   Do not supply the edited file or future implementation. Log what
   the instructions specify, any unavailable checks, partial proposals
   and unanswered questions. Commit these records before opening the
   production changes. The request writer is also the developer here.
4. Separate any subsequent development from the first requests. Identify
   which requirements the checks support. Compare how much assistance
   is necessary to produce a working edit, which parts were supplied
   explicitly and how much changed in production. Apply real proposals
   and test previous behavior as well as the new paths. Count a full
   commit only if the editor supplied all changed files.
