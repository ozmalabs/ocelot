# Can a test distinguish which lesson to use?

31 December 2026. Start with the [reached statement](ocelot-reached-statements.md)
exercise. It still needed `guard`. The question here is whether supplying
a file and a failing suite suffices once several changes have been
demonstrated, even if the instructor supplies no operation or operands.
This implements the [proposed comparison of guidance levels](ocelot-coding-research.md#4-measure-transfer-beyond-a-familiar-diff).
It also tests what happens when the upstream suite admits a wrong change.

## Plan before trying the comparison

```mermaid
flowchart LR
 A[Demonstrate several operations on other examples] --> B[Restart and collect eligible lessons]
 B --> C[Bound all tests before trying them]
 C --> D[Read the failing regions and complete the words]
 D --> E[Verify each tested change independently]
 E --> F{How many distinct supported results?}
 F -->|None| G[Report the gap]
 F -->|One| H[Show one checked preview]
 F -->|Several| I[Ask for another check]
 I --> J[Rerun on a more discriminating suite]
```

* Require an explicit request to compare the lessons using trusted
  checks. Let the graph build the requests from its verified
  demonstrations. Keep the same syntax and coverage requirements as
  the single-instruction exercise. Exclude missing output-only words,
  operations needing a review, and steps with no independent evidence.
  Account for exclusions. Do not turn a question into permission.
* Budget for all eligible comparisons. An untried alternative,
  changed lesson, inconsistent parent, exhausted budget or uncertain
  location must prevent a silent selection. Verify every comparison
  belongs to this request, this source and the unchanged suite.
* On the known Ozma parent, try a guard, a competing operation that
  can omit the call and at least one operation with different syntax.
  The current tests cannot distinguish retaining the call from omitting
  it. First withhold the check using an initialized event. Then add it.
  Compare the returned text with the known region only after both runs.
  Try another task where the guard would be wrong. Change the order
  of training. Track the demonstrations, suite runs and extra evidence.
* The user still picks a file and tests. New source inspection,
  arbitrary commands, generating project-specific strategies and
  applying patches are outside the comparison.
