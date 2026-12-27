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
