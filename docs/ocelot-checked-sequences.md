# One test suite for a sequence of learned changes

30 December 2026. Start at `5efd0bc3`.

[The last Studio run](ocelot-studio-without-positions.md#result)
required the teacher to choose which steps to check and which
outcomes to expect at each. Can we give Ocelot an ordered list
of lessons and the final tests once, then get one proposal?

[Foundations and Challenges of Multi-Fault Program Repair](https://omarbat92.github.io/omar-website/Confpapers/MFAPR.pdf)
separates evidence for a partial change from validation of the
combination. [MultiFixer](https://arxiv.org/abs/2607.26591)
also treats coordination and ordering as problems in their own
right. We supply the order here. [Beyond Fail-to-Pass](https://arxiv.org/abs/2607.19843)
describes how a weak reproduction test can agree with an incorrect
fix. We will test how much the suite misses by removing changes
and running separate checks. These studies motivate the questions.
Their benchmark results are not estimates for Ocelot.

## Plan

```mermaid
flowchart TD
 A[Supply one file, ordered lessons and a trusted suite] --> B[Read the current version]
 B --> C[Graph requests supported single edits]
 C --> D{Any complete fix}
 D -->|No| E[Compare the singles and all pairs]
 D -->|Yes| F[Look for a unique smallest winner]
 E --> F
 F -->|No| G[Withhold the entire proposal]
 F -->|Yes| H[Verify version, evidence and effects]
 H -->|Another lesson| B
 H -->|End| I[Run the suite on the combined file again]
 I -->|Anything missing, failing or stale| G
 I -->|All pass| J[One preview against the original file]
```

1. Reuse the graph's current placement requests, receipts and
   counterexamples. Keep the ordinary one-step preview unchanged.
   For each step discard regressions and changes with no gain.
   Require one candidate to cover **all** gains made by any
   surviving candidate at that step. Prefer a single edit when
   it covers the same checks as a pair. Refuse ties or incompatible
   improvements. A partial result must never be offered for application.
2. Keep one suite and the same names throughout. Recheck the actual
   intermediate bytes, outcomes, lesson evidence and links between
   steps. Prevent a failed sequence from turning its partial progress
   into a permanent rejection of an intermediate change.
3. Test reloading, ties, different subsets of failed checks, tests
   that change mid-run, withdrawn demonstrations and missing rules.
   Include plain and instructed lessons. Offer an explicit CLI path
   using disposable Python tests. Keep ordinary previews passive.
4. Reuse the 15 Studio checks from the first step onward. Give five
   lessons in the previous order. In a probe, two examples combining
   the event parameter with registration for capture loss produced
   a single proposal. Use this joint lesson because the parameter
   alone has no observable benefit until the guards use it.
   Retain that split as a negative control. Preserve the known file
   and the browser checks for grading. No position hints.
5. Separately measure interaction on fresh small programs. Include
   changes that require a pair and a later step, a wrong order,
   competing answers, an unmeasured regression and an incomplete
   final suite. Count checks, instructions, withheld proposals and
   errors. These are controlled exercises on an inspected history,
   with no claim about independent issue solving.
