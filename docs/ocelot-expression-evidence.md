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

## Results with the operation supplied

The [five records at `b340fe5b`](../evaluation/reports/ocelot_native_20261229/field-transfer/ranges)
show three exact recoveries from the 18 exposures. The tests
detected ten mistakes. The other eight passed unchanged. No
incorrect preview appeared and all 13 original controls were left
alone in 26 additional suite runs.

| Evidence | Exact restorations | Runs on altered files |
|---|---:|---:|
| [Visits](ocelot-comparing-bindings.md#results) | 4 | 712 |
| [Visits and a traceback line](ocelot-traceback-evidence.md) | 1 | 192 |
| Visits and an exception range | 3 | 202 |

Both Studio iterables were restored, one in 18 runs and one in
six. The third Studio example still had two passing spellings.
The SDK retained one exact recovery. In a multiline call, the
range can include a read that starts below the first line of the
frame. The SDK comparison used eight additional runs. In both
OzmaOS cases the failure still surfaced after the altered read.
In Ozma and Ozagia no failing traceback entered the module.

The tests in these comparisons are the same. Combining their
records, retrying the six detected refusals from the visits-only
comparison with range evidence would have returned six exact
restorations for 760 runs. The most expensive case would have
used 220. Trying the ranges first would have used 674 total but
286 for one case, over the 256 limit for a single comparison.
These are sums over separate requests. Dropping an alternative
can make a different answer look unique. Keep the restriction
explicit and inspect each result.

## Reproduce a case

The [CLI test](../tests/test_practice_completion_migrated.py)
teaches field substitution, saves a session and loads it to repair
`first["old"] or second["old"]`. Either of two edits passes. One
short-circuits the second read. One changes the missing key.
With the range, Ocelot suggests the second in six checks.

```bash
python -m pytest -q tests/test_practice_completion_migrated.py \
    -k 'frame_position or occurrence_coordinates'
```

For the five projects use [the same command as for lines](ocelot-traceback-evidence.md#a-case-where-it-helps)
at `b340fe5b`. When a trusted observer supplies `positions`, use
one `[start_line, end_line, start_column, end_column]` entry per
frame. Line numbers start at one. A missing range represented by
`null` cannot justify an expression. The CLI collects these for
whole expressions with `--require-frame`. A custom line-only
observer can still omit the entire field. Within-statement lessons
use their original file and line restriction.

Next, [remove the choice of operation](ocelot-selecting-an-instruction.md).
