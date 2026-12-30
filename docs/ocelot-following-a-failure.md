# Follow a failure into another function

31 December 2026. The [joint request](ocelot-sharing-a-keyword.md)
needed two tests to identify two declarations. In practice a public
caller may be the only way to see a failure. What evidence would
justify a second edit when the only visible failure count stays at one?

## Observation before changing the rules

At `2a2d24d0` give the existing four examples, the Ozagia parent
module and just `test_original` and `test_run`. Omit the check that
directly requests a new keyword from `dispatch_once`. In six readings
the graph refused to release an edit. I traced both unsuccessful
versions separately. Both had changed the outer function. Both
reached a new rejection of the same keyword at `dispatch_once`.
That name is the receiver in the graph's explanation of how it
would forward the option. This is a known case.

## Plan

```mermaid
flowchart TD
 A[Observe one rejected argument twice] --> B[Compare all taught operations]
 B -->|One passing version| C[Keep the ordinary result]
 B -->|One repeated unsuccessful edit| D[Observe that intermediate version twice]
 D --> E[Verify the test, signatures, keyword and learned receiver]
 E -->|Agree| F[Request both edits on the original version]
 F --> G[Repeat both single changes and their combination]
 G --> H[Check the first attempt really is part of the successful pair]
 H --> I[Freeze the file and check both held callers]
```

Use a new opt-in for a single Python file and one further call.
Keep the existing single and joint requests unchanged. The graph
must select the intermediate version, identify the second declaration
and authorize further measurements. The adapter can transport the
requested versions and observations. Do not infer the second change
from a function name alone. A repeated unsuccessful change might
have affected a check for an unrelated reason.

* Continue only after one demonstrated forwarding change failed
  identically twice. Require the same failed checks and the same
  verified rejection twice at the demonstrated receiver in the
  intermediate file. Resolve its unique original declaration even if
  the first edit moved the definition. Recheck the whole budget.
* Use the existing joint comparison on the original source, including
  the repeated singles. Withhold on an inconsistent trial, an unrelated
  instruction, a single winning version or changed evidence. Stop
  after the pair even if there is a third rejection.
* Try a different module and a decoy. Remove the second evidence,
  vary the target, change the budget and reverse declaration order.
  Test the command after a restart. Compare the old and new requests
  on Ozagia. No credit for a partial match. Count all checks and run
  the previously withheld caller tests separately.

## Result

At `27e3ab4a` the graph selected `relay baseline_ref` and reproduced
**all bytes of the one changed file** in Ozagia `c9107397`. I supplied
the parent package, file name, four short demonstrations of passing
an option, one existing behavior and the new outer behavior.
I gave no instruction, declaration name or location at inference.
This is a supervised replay of an inspected commit. The controls used
the same code, lesson order and maximum budget of 16 runs.

| Request | Visible checks | Readings | Whole file |
|---|---:|---:|---|
| [Ordinary single target](../evaluation/reports/ocelot_native_20261229/following-a-failure/outer.json) | 2 | 6 | Withheld |
| [Follow a rejection](../evaluation/reports/ocelot_native_20261229/following-a-failure/follow.json) | 2 | 16 | Exact |
| [Two initial targets](ocelot-sharing-a-keyword.md#result) | 3 | 10 | Exact |

The first six runs included two traces of the parent and two passes
over the parent and outer edit. The additional two traces of the
outer edit joined `run_once` at line 59 to `dispatch_once` at line 17.
Both reported the same unbound keyword in the same failing check.
The next eight runs measured the parent, inner edit, outer edit
and pair twice. Only the pair passed. Two held behaviors passed
after the candidate was saved. The 214 original
`tests/test_outcomes*.py` tests passed on both the archived parent
and the resulting copy. Two complete executions gave identical
records. The previous two-target exercise was also unchanged.

The [graph rules](../scripts/practice_dependencies.py) check
the original observations again before releasing the pair. A test
that changed the first attempt's receipt during the fifteenth run
initially exposed a missing check. The final rules reject that
change. All [42 focused tests](../tests/test_practice_dependencies_migrated.py)
passed. Removing any one of the three new rules interrupted the
request. The adapter only retains the last file for a digest-checked
read. The graph supplies the order of observations and creates the
second comparison.

## Try it

Load lessons that demonstrate adding a default and forwarding the
value to a call. Give a trusted unittest file and a Python module.
Use the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises).
The caller observer needs CPython with `CALL_KW`. Preview only.

```bash
python -m scripts.ocelot_code --root example --file target.py \
    --load-session lessons --compare-lessons --follow-keyword \
    --test-edits test_posting.py --trial-budget 16 --explain
```

Use an empty temporary directory for the two historical comparisons.

```bash
work=$(mktemp -d)
study=evaluation.repository_coding.transfer.keyword_worker
python -m "$study" ../ozagia "$work/control.json" --outer
python -m "$study" ../ozagia "$work/follow.json" --follow --candidate "$work/worker.py"
```

A single sufficient edit returns immediately. A second attempt needs
one repeated unsuccessful version with a known forwarding receiver
and another matching rejection inside this file. A dependency in
another module, a chain of three edits and unfamiliar transformations
remain outside this experiment.
