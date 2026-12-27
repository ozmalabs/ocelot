# Sharing an existing implementation with a new method

27 December 2026. The SDK request `5f1e4965` was one of the
[eight first misses](ocelot-sibling-repairs.md#first-answers). The
unmodified test calls `History.invalidate`. That method is absent from
the parent. The request also changes how the program identifies findings
when a premise's contents change. The two upstream tests do not fully
specify this second behavior.

## Starting point and research

This is a development exercise after inspecting the answer.
At `d774990f` we supplied [three demonstrations and six steps](../evaluation/repository_coding/transfer/sdk-history.json)
alongside the subject. The old CLI needed the transition step serialized
as a single command with a quoted JSON argument. The
[baseline](../evaluation/reports/ocelot_transfer_20261227/history/method-before.json)
found the right file among 468 sources, bound the two demonstrations
in `assess`, then stopped on extraction. It released no partial patch.
Guidance took 1,148 UTF-8 bytes including separators. The historical
change added 1,053 bytes of production text, counting line endings
and excluding diff prefixes. Neither count measures developer time.

[PyCharm's Extract Function](https://www.jetbrains.com/help/pycharm/extract-method.html)
provides a useful reference for moving selected statements and
choosing the inputs of a new method. The [Python execution model](https://docs.python.org/3/reference/executionmodel.html#binding-of-names)
explains why examining one line at a time misses dependencies.
A binding anywhere in a function can change what a name means earlier.
Use a conservative subset of ordinary instance methods. Recheck both
the call and helper after subsequent edits.

## Work and acceptance

```mermaid
flowchart TD
 A[Retain original refusal and guided baseline] --> B[Check all dependencies crossing the selected boundary]
 B --> C[Move an intact tail behind an instance method]
 C --> D[Add a state transition with a stale-version check]
 C --> E[Reuse existing block lessons and report projection]
 D --> F[Compose on the original SDK inventory]
 E --> F
 F --> G[Apply the diff and verify the saved proposal]
 G --> H[Check lifecycle and identity changes on additional inputs]
 H --> I[Measure how much guidance can be removed]
```

1. Accept a named direct assignment at the start of the tail. Reject
   ambiguous declarations, overwritten or missing inputs and changes
   in control flow across the boundary. Allow an explicit repeated
   lookup from a mapping under its original guard. Name any new mode
   parameter and the value to use on the original route.
2. Derive the new method from existing state reads, a checked version,
   the worker's arguments and the returned fields. A caller specifies
   which prior values to retain and which to clear. Withhold incomplete
   transitions, name conflicts and attempts to change the checked head.
3. Verify that the original path remains intact on extraction alone.
   Keep both SDK tests, the applied diff, an independent recheck after
   restart and additional checks on different input histories. Test a
   renamed case outside the SDK and require a repeat to be idempotent.
4. Compare exact source bytes, supplied instruction bytes and preserved
   behavior. Keep all examples used to develop the operator visible.

## Can a smaller request specify the same job?

Before implementing shorter instructions, [the compact plan](../evaluation/repository_coding/transfer/sdk-history-compact.json)
took 575 UTF-8 bytes. The editor at `f77484a8` refused its first operation.
It could produce the full patch with the original 1,148 bytes. The smaller
request names the index to follow, the record to enrich, the original
method and the desired transition. It still supplies a fallback call,
documentation and error text. Both conditions use the same subject.
The compact instruction digest is
`37a6c6e25e754a0596c728e131f55d0ab3b30625a43a6fa7b5a64fcfc276d42f`.

[CODESTRUCT](https://arxiv.org/abs/2604.05407) describes selecting
syntax entities by name. In this experiment existing source supplies
the loop names, key projection and iteration order. Check the same
declarations again after composing the edits. Require the exact same
applied patch as the long plan and test a second domain with different
names. Keep the graph evidence for each source choice.

[Research on unnecessary edits](https://arxiv.org/abs/2611.34875)
suggests replaying the tests without part of a patch. Here we omit
groups of instructions and generate each variant afresh. This can
reveal holes in the tests. A passing subset alone gives insufficient
reason to discard a requested behavior.

At `f77484a8` the two upstream checks still passed after omitting either
the identity change or the choice of event for unavailable investigations.
A check varying the type of a premise at fixed revisions caught the first
omission. A separate read of the ledger feed caught the second. Leaving
out the transition failed one upstream check and five additional ones.
Omitting the stored status stopped the editor before release. The
[replay](../evaluation/repository_coding/transfer/method_checks.py)
keeps the two upstream checks separate from the nine added checks.
