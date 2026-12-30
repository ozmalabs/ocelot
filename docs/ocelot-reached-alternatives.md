# Which reached occurrence should change?

31 December 2026. In `fc1f9ac` from the exposed iterator exercises,
seven regions fit the demonstration. The failing check visited
two, at lines 1384 and 1394. The first used `iterable`, the second
`it`. The old rule returned `ambiguous_region`. A word supplied by
hand would still match other functions.

The upstream solution introduces an inner conditional. The original
teaching would add a new occurrence of the selected grammar unit.
The renderer refused to cross that boundary. Keep that check and
measure a constant-size teaching that filters out empty lists. This
can give the intended behavior while differing from the reference.
Keep both the attempted teaching and the revised one visible.

## Plan

```mermaid
flowchart LR
 A[Find all complete regions reached by every failure] --> B[Read a full instruction at each region]
 B --> C{Distinct instructions and budget for all?}
 C -->|No| D[Withhold and explain]
 C -->|Yes| E[Test each at its observed position]
 E --> F[Repeat in reverse order]
 F --> G[Recheck each window and all measurements]
 G --> H[Return only a unique passing change]
```

Require explicit `--compare-bindings` and a budget for choosing
between reached statements. Preserve the original refusal on
earlier commands. Reject repeated complete instructions, more than
eight alternatives, overlapping predictions, stale measurements
and instructions that do not resolve to their measured window.
Never silently substitute a passing edit in an unvisited function.
For a multi-lesson comparison count the entire request against one
budget. Exercise words with a common first operand, omissions,
different failures, multiple passing alternatives and a restart.
Use one real history from the development set. Do not inspect the
[new cases](ocelot-native-library-transfer.md) until the freeze.
