# What would another check tell us?

30 December 2026. A [two-check suite](ocelot-check-a-group.md#result)
accepted an incomplete change in Ozagia. All the evidence
needed for a warning was already present. Trying the omitted
site alone left exactly the same test failing.

[Mutation-guided diagnosis of regression suites](https://arxiv.org/abs/2604.01518)
uses alternative versions of a program to find gaps in tests.
[An evidence framework for patch correctness](https://arxiv.org/abs/2611.10837)
examines how far the reported tests support a claim about a
repair. Ocelot can use the alternatives that it measured while
selecting a site. A passing check on one of those alternatives
might still be insensitive to a relevant change.

## Compare the observed cases

For a single lesson with a unique smallest passing choice, take
each omitted location. Compare the original with a version
changing that location alone. If pairs were tested, compare
each pair containing it with the corresponding change at just
the other site. The graph reports a location if **every measured
comparison leaves every named result unchanged**.

This involves no extra execution. Switching which test failed
counts as a difference even if the totals stay the same. A change
to a result only in combination also counts as a difference.
[The tests](../tests/test_practice_placements_migrated.py)
exercise both cases and loss of an existing pass.

In the [repeat on Ozagia](../evaluation/reports/ocelot_native_20261229/checked-groups.json)
the weak suite still produced the partial preview. It now flagged
line 322, the one missing location. The three-check suite selected
both lines and reported no remaining site. No other result changed.
This is a prompt to test the location. An unchanged result can
also mean that the alternative is equivalent or irrelevant.

## Find a distinguishing input

Consider these two candidate implementations of `held`. A test
at zero exercises the changed line and passes either way.

```diff
-def held(n): return n * 3
+def held(n): return n * 6
```

The teacher has already shown two changes from three to six. A
test on `billed(4)` requires 24 and one on `legacy(4)` requires
12. Only the change to `billed` passes the suite. Can Ocelot
suggest a concrete input where the versions of `held` disagree?

```mermaid
flowchart LR
 A[Compare measured singles and pairs] --> B[Report sites with unchanged outcomes]
 B --> C[Read the two return expressions]
 C --> D[Bind the readings to the versions already tested]
 D --> E[Ask the existing graph for a distinguishing input]
 E --> F[Verify both predictions independently]
 F --> G[Supply each answer as another test and compare previews]
```

## Try the question

Use the [trusted suite setup](ocelot-select-by-checks.md#try-a-trusted-suite).
From the Ocelot checkout the following command creates a temporary
example, reloads the lesson and runs each answer as an additional test.

```bash
python -m pytest --require-current-engine -q tests/test_practice_placements_migrated.py \
  -k question_an_omission
```

Here is the question from `--test-edits test_fees.py --explain`.

> What should held return for n=-1? The original and this edit alone predict different results (-6 or -3).

| Expected output for `held(-1)` | Versions tested after the original | Preview |
| --- | ---: | --- |
| Unspecified | 3 | Change `billed` and flag `held` |
| −3 | 3 | Change `billed` |
| −6 | 6 | Change `billed` and `held` |

The last two runs each started from the same saved lesson. The
instructor supplies the expected result. The graph never promotes
either prediction to an assertion. A negative input may be outside
the intended domain of a particular application.

## What the graph knows

[One rule](../scripts/practice_placements.py) checks the location
and both source digests against the recorded experiment. The bytes
outside the return expression must match. The graph compares the
original function with the edit at this location alone. It uses
[the function evaluator](../scripts/practice_effects.py) on a small
grid of integers, with up to three arguments. It rejects an input
if an intermediate result is out of range.

No further project code runs to find the input. Removing the rule
preserved the warning, patch and four observations in the first
run. It removed the suggested question. A different version,
location, owner or record of the preview also blocked the question.

A warning can stand on its own. The return may use a helper, the
two expressions may agree on the grid or the difference may be
outside the arithmetic bounds. None of these cases establishes
equivalence. In the Ozagia example the return grammar cannot
express the file operation, so the warning still identifies only
the location.
