# A preview that depends on another learned edit

30 December 2026. Start at `c1a989b0`. With [two lessons](ocelot-missing-inputs.md)
a person can supply a missing name, check the first preview in a
temporary copy and issue the original instruction again. Can the
graph check both together before returning a single patch?

[Learning action models from partial traces](https://www.sciencedirect.com/science/article/abs/pii/S0004370224001929)
studies what observations tell us about preconditions and effects.
[RVReplan](https://www.sciencedirect.com/science/article/pii/S0957417426034135)
looks at discrepancies between expected and observed execution.
A parameter can parse correctly while changing the wrong interface.
We want the original observer to confirm the change at the actual
use of the name. The developer still has to choose how to supply it.

## Plan

```mermaid
flowchart LR
 A[Request an edit] --> B[Identify one unmet need]
 C[Explicit second instruction] --> D[Check against current suggestions]
 B --> D
 D --> E[Preview a supplier against the original file]
 E --> F[Read back the intermediate file in memory]
 F --> G[Reissue the original request]
 G --> H[Check site, scope, expected effect and both lessons]
 H --> I[One reviewable patch]
 H --> J[Withhold both edits on a mismatch]
 D --> J
 E --> J
```

1. Reuse the ordinary evidence, permission and readback checks
   at every stage. The graph asks the adapter for observations.
   The adapter never writes or executes project files.
2. Require one supported supplier with the right words and the
   same owner. Require a single use at the original site. Check
   the compiler observed the promised new local in that scope
   and the old matching record survived the first edit.
3. Reload after teaching and between observations. Remove a
   rule or example, change the offer, try a different file,
   choose the wrong enclosing record, omit a needed effect and
   introduce an extra effect. Try non-code records too.
4. Compare with the [two manual previews](ocelot-instructed-insertions.md#ozagia)
   and the closed history. Count a pair of edits separately from
   a complete file. Execute generated examples in isolation and
   preserve the original sources.
