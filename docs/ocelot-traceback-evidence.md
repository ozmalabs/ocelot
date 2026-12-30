# Can a traceback narrow a learned change?

31 December 2026. At `ae754d76`, the [all-object comparison](ocelot-comparing-bindings.md)
recovered two OzmaOS and two SDK substitutions. At least five other
detected failures had an object with more than five candidate words.
The CLI already collects exception frames in its unittest observer.
The graph reads visits and discards this extra distinction.

## First look at the observations

There are two different times to collect a pytest failure. A probe
in `pytest_runtest_call` saw no relevant frames in the 10 detected
cases. Some tests are unittest methods. A second probe waited for
the report and preserved repeated subtest frames in one record per
method. In all three Studio examples, one of the three failures
contained the altered line. A different failure contained a later
line handling an exception. In the two OzmaOS examples, exceptions
pointed to the line after the altered read. A traceback can show a
consequence of a fault. Treat restricting a search to those frames
as a separate question.

## Plan

```mermaid
flowchart TD
 A[Two observations of the failing tests] --> B{Do labels, visits and frames agree?}
 B -->|No| C[Withhold]
 B -->|Yes| D[Keep inputs reached by every failure]
 D --> E[Require a matching frame from at least one failure]
 E --> F[Check the full cost before trying alternatives]
 F --> G[Verify the changed sites against both kinds of evidence]
 G --> H[Return a unique tested preview or explain the gap]
```

1. Add an explicit restriction for the existing trusted suite.
   Retain behavior on the original commands. Without approval,
   a trace alone cannot choose a change. Keep this in graph rules.
2. Require each failure to reach the candidate and at least one to
   have a frame on a changed site. A different file at the same line,
   a passing test or a frame at another occurrence cannot stand in.
   Exercise unavailable, malformed, changed and contradictory readings,
   unknown locations, ambiguous cases and repeated uses. Verify the
   budget and altered interpretations of the same examples.
3. Measure all 18 exposed field mistakes and the 13 clean controls,
   keeping earlier results. Change only the evidence restriction and
   collection of traceback lines. Count losses, new recoveries,
   unchanged originals, incorrect patches and suite runs. Separately
   count the cost of trying a narrower scope only after a refusal.
4. Test an operation other than field substitution on a small package.
   Withhold the operation, operands and location. Compare coverage
   alone and coverage with a traceback after restarting. Keep the
   competing lesson and repeated test checks in force.

## A failure line ruled out three correct edits

[The records at `59f1beeb`](../evaluation/reports/ocelot_native_20261229/field-transfer/frames)
contain both observations for each change. The original comparison
needed 712 runs across 18 alterations and returned four exact
restorations. The extra restriction cost 192 runs and returned
**one**, also exact. No incorrect patches were shown. All 13 clean
controls stayed untouched in a further 26 runs.

| Repository | What happened with line evidence | Runs on altered files |
|---|---|---:|
| Ozma | One failure with no frame in this file. Three undetected. | 8 |
| OzmaOS | Both errors surfaced one line after the wrong read. One undetected. | 6 |
| SDK | One exact restoration, one miss, one oversized vocabulary and one undetected. | 130 |
| Studio | Two oversized vocabularies and one ambiguous result. | 40 |
| Ozagia | One failure with no frame in this file. Three undetected. | 8 |

Trying the broader comparison first and then retrying each of its
14 unchanged results would have cost 774 runs and produced the
same four restorations. Retrying just the six detected refusals
would have cost 758 runs. These sums combine separate runs of the
same examples. Ocelot does not expand or change the requested scope
automatically.

In Studio, lines 91 and 100 have both an iterable and expressions
using the loop variable. Matching on line alone kept six candidate
words for the loop variable even when the iteration couldn't start.
[Which expression raised the exception?](ocelot-expression-evidence.md)
examines this issue separately.

## A case where it helps

The [package test](../tests/test_practice_package_migrated.py)
teaches argument order using examples, saves the graph, then
offers it a two-file project. The failure reaches the same call
shape in both files. With coverage alone the graph withholds a
patch. With `--require-frame`, the traceback enters `task.py:7`.
Ocelot proposes `lead with worker before job` there after six suite
runs and leaves `history.py` alone. The CLI only prints a preview.

```bash
python -m pytest -q tests/test_practice_{package,completion}_migrated.py \
    -k 'frame or traceback'
```

To repeat the [project comparison](ocelot-field-transfer.md#repeat-a-run)
with traceback lines, pin `59f1beeb`. Later versions also collect
expression positions on this command.

```bash
python -m evaluation.repository_coding.field_transfer "$siblings" "$out/frames" \
    --check --vary-quotes --trial-budget 256 --same-context --omit-receiver \
    --compare-bindings --require-frame
```
