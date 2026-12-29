# Which change can make progress first?

30 December 2026. Start at `f9bb5dd2`.

The [fixed suite](ocelot-checked-sequences.md#results) accepted
five Studio lessons in one order and stopped when movement came
first. The [same problem in Python](ocelot-checked-sequences.md#what-weak-evidence-misses)
kept six price changes from succeeding. The order is often
known only to the person who has already solved the problem.

## Plan

```mermaid
flowchart TD
 A[Accept an explicit request to try a different order] --> B[Find the first unused lesson untried on these bytes]
 B --> C[Try single edits and pairs against the fixed suite]
 C --> D{One nonregressing improvement}
 D -->|Yes| E[Stage it and validate the whole history]
 D -->|No progress, tie or no applicable change| F[Keep the current file]
 D -->|Evidence changed or failed review| G[Withhold every change]
 E --> B
 F --> B
 B -->|No further progress| G
 B -->|All steps used, all tests pass| H[Confirm the entire patch and check earlier reviews]
```

* Preserve the exact order by default. Require an explicit opt-in
  to postpone steps. Retain supplied priority among available steps.
  Let the graph choose the next request. Never retry a blocked
  lesson on the same version. Do not infer progress from the number
  of steps taken. Do not ignore a failed review, a stale file or a
  missing check. Recheck the chain of evidence after any postponement.
* Every instruction must succeed once. One new file can make all
  remaining lessons eligible again. With at most eight steps the
  longest possible history has 36 attempts plus a final confirmation.
  Give no credit for an incomplete sequence. Keep exact identities
  for repeated instructions and the actual order of the completed
  lessons for checking earlier feedback.
* Compare supplied order and permission to reorder in six small
  Python layouts. Include a fresh saved session, disabled rules,
  missing information, a chain with only one workable order and
  cyclic requirements that block each other.
* Separately try **all 120 permutations** of the same five Studio
  lessons. Use a fixed set of tests and report actual changes, run
  cost, reasons for stopping and how often the previous proposal
  was recovered. Compare strictly ordered runs on the same inputs.
  Grade proposals independently, including any different outputs.
  This measures sensitivity to an instructor's ordering on one
  known task. No instruction or example is inferred from the
  historical patch during selection.
