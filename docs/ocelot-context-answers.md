# Confirm a familiar change in a new context

29 December 2026. At `2568634f` the graph can remember an identical
change made twice. It can also ask whether a new use with different
neighbours should change. In the [other-file study](ocelot-native-learning.md#protocol-for-one-additional-answer)
the teacher had to type out the required change or mark a protected
line. In four of the five lessons with questions, the remembered
change and the original line would have sufficed as choices.

## Plan before implementation

```mermaid
flowchart LR
    A[Observe two independent edits] --> B[Recall on a different input]
    B --> C[Find the missing or new context]
    C --> D[Offer the remembered result and the original]
    D --> E[Save and reload]
    E --> F[Check the answer against the current evidence]
    F --> G[Teach the choice at just this position]
    G --> H[Preview again]
    G --> I[Reload and test on other files]
```

* Keep the original context and coverage of the question visible.
  Do not offer this shortcut when there is no single remembered
  answer. A partial exception must not silently disappear. Test the
  graph outside code and in both line and syntax modes. Reject stale
  questions or changes to the file, choice type or evidence.
* Repeat the study using the same order and teacher. Supply one of
  the displayed choices or abstain if neither matches the recorded
  outcome. Count the cost of any abstentions. Exclude the entire
  queried file. Compare with supplying the correct line, including
  unaffected files and controls. Check the effect of a mistaken
  confirmation separately. These files have already been inspected.
