# Which expression raised the exception?

31 December 2026. In two Studio exercises, several reads occur
on one [traceback line](ocelot-traceback-evidence.md). The
exception happens while starting to iterate. One expression on
that line supplies the iterable. Others use the loop variable.
They need different evidence.

[PEP 657](https://peps.python.org/pep-0657/#motivation) describes
this problem for code coverage. Python exposes
[instruction positions](https://docs.python.org/3.14/library/dis.html#dis.Instruction.positions)
with [UTF-8 byte offsets](https://docs.python.org/3.14/reference/datamodel.html#codeobject.co_positions).
A probe on CPython 3.14.10 found ranges 65–84 and 57–74,
respectively, for the two exceptions, counting from zero and
excluding the end. These correspond to `journals['seconds']` and
`studio['seconds']`. Instruction tracing in the same probe missed
visits on some first tests. Only use the exception positions here.

## Plan before scoring

```mermaid
flowchart LR
    A[Collect the two original test runs] --> B[Check ordered frames and source bounds]
    B --> C[Find whole input expressions inside a reported range]
    C --> D[Require coverage from all failures]
    D --> E[Compare all affordable alternatives twice]
    E --> F[Verify actual sites against original ranges]
    F --> G[Preview one tested result or withhold]
```

1. Use the existing `--require-frame` restriction for whole
   expressions. Supply coordinates from the trusted observer.
   The graph decides containment. Preserve line evidence for
   line-oriented observers and the separate `--within` operation.
   Leave the default and its suite identity alone.
2. Carry ranges through inference of the shared word, input,
   placement groups and final proof. Test a same-line choice
   where both possible fixes would pass. Test partial overlaps,
   malformed or changing observations, UTF-8, multiline ranges,
   a restart and a combined edit.
3. Repeat the 18 known alterations and 13 clean controls. Record
   losses, incorrect patches, costs and refusals. The same cases
   suggested the improvement. This cannot estimate fresh success.
   A precise exception can still identify the wrong expression.
