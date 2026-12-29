# Which calls did the suite miss?

30 December 2026. Start at `d2683ab4`.

All six [omitted caller examples](ocelot-checked-sequences.md#what-weak-evidence-misses)
passed the supplied checks but changed what `partner()` returned.
The graph can [remember the failure](ocelot-sequence-review.md)
once someone provides the missing check. Can it ask about the
specific untested use before anyone tells it that it mattered?

## Plan

```mermaid
flowchart TD
 A[Observe the existing run on the parent file] --> B[Keep measured lines tied to the suite and source]
 C[Finish a checked proposal] --> D[Read declarations and direct calls in both versions]
 B --> E[Graph compares these facts with the receipt]
 D --> E
 E --> F[Find changed definitions with unchanged callers]
 F --> G[Identify call lines missing from the parent observations]
 G --> H[Ask which outcomes the caller should keep]
 H --> I[Teacher can add checks or challenge the preview]
```

* Use the existing named Python tests. Do not run new code or
  create tests on the user's behalf. The question is advisory.
  A caller might be *meant* to see the new value. No rule may
  classify the patch as wrong just because it found such a call.
* Compare source facts and test evidence in the graph. Limit this
  first reading to a direct use of a uniquely named top-level
  function by another unchanged function in the same file.
  Keep the question specific to the source path, checked patch
  and suite. Distinguish absence of line observations from a test
  that actually asserts the right behaviour.
* Try a single change and a sequence. Test uncalled functions,
  called functions, a skipped branch in an otherwise exercised
  caller, local shadowing, method calls, duplicate declarations,
  a suite that executes a call but ignores its value, a changed
  receipt, a missing graph rule and reload.
* Repeat the six cases with the omitted obligation, with a
  requirement to preserve the old value and with a requirement
  to accept the new value. Measure questions and actual outcomes
  separately. Preserve the unassisted proposals for comparison.
