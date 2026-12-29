# Teach a change inside a working method

30 December 2026. Start at `75f7b391`.

The [one-example comparison](ocelot-one-sequence.md) saved about
half the teaching text but still required a small demonstration
written specially for the lesson. Can the developer point to a
method they have already edited? Can Ocelot tell which statements
changed, retain that part and find analogues in other methods?

## Plan

```mermaid
flowchart LR
 A[Observe an edited body] --> B[Align its unchanged ends]
 B --> C[Find complete children on both sides]
 C --> D[Check retained groups]
 D --> E[Teach only the selected sequence]
 E --> F[Ask about another body]
 F --> G[Check refusal or learn from consent]
 G --> H[Measure later transfers]
```

* Reuse the graph's comparison of sequences and its grammar
  boundaries. Preserve original source coordinates. Check insertions,
  removals, mixed indentation, identical arguments, competing
  locations and missing groups. Keep this opt-in.
* Repeat the two guided Ozagia changes from a single actual edit in
  the original file. No synthetic class or separate demonstration.
  Exclude the known first edit and any edited site approved by a
  teacher from the remaining predictions.
* Freeze a selection of changed method bodies from the five project
  histories. Compare ordinary recall, reviewable location matches,
  useful questions and subsequent predictions. Hold the remainder
  of the change outside the agent. Count requests to modify
  unaffected bodies separately. Record duplicate history and prior
  exposure, and label replay as development.
