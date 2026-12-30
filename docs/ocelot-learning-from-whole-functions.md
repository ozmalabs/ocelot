# Teach the change using two real functions

31 December 2026. The [fragment exercise](ocelot-learning-argument-placement.md)
taught examples of uniform length. On `08f6feb9` teaching two real
Ozagia functions failed with `unsupported_instruction`.

| Selected function | Before | After | Description |
| --- | ---: | ---: | --- |
| `dispatch_once` at `c9107397` | 250 | 269 | `pass baseline_ref` |
| `investigate` at `f69c6db6` | 101 | 111 | `pass sources` |

The counts are syntax fields after finding the changed region.
The first example exceeds 128 fields. The two examples also differ
in length, layout, names, intervening statements and the type of
the previous parameter. In both examples the new parameter and use
repeat the corresponding earlier groups under a fresh name.
Recognizing that relation should let the graph explain more than
the common prefix of these records.

## Plan

```mermaid
flowchart TD
 A[Pin two original function pairs and their instructions] --> B[Reproduce the teaching failure]
 B --> C[Locate the varying word in the graph]
 C --> D[Require complete replay of both demonstrations]
 D --> E[Compare the added groups with their proposed sources]
 E --> F[Save the relation with the evidence for this lesson]
 F --> G[Reload and try a new name on new code]
 F --> H[Exercise the outer worker with its inner function already changed]
 G --> I[Check conflicts and changed teaching after restart]
 H --> I
```

* Preserve ordinary short instruction learning. Bound the separate
  comparison of complete Python functions. Keep the learned relation
  on the graph with the examples and their normal invalidation rules.
* Supply the function boundaries and describe each change. The
  examples themselves remain intact. Require two different names
  and receivers, one varying instruction word and a replay of every
  field and syntax group. Exclude opaque defaults and ambiguous
  forwarding sites. A different type or default can only travel
  when the demonstrations actually exhibit the same relation.
* Compare an explicitly named edit and one derived from failing
  calls. Keep the option of refusing the edit. Changing a
  demonstration or the graph relation must not leave a stale patch.
* Score the new-name exercise separately. The outer worker
  `run_once` belongs to the same commit as the first example and
  uses a word seen during teaching. It is a check of supervised
  reuse. Neither exercise changes the library scores.

## Results

[Before training could handle these examples](../evaluation/reports/ocelot_native_20261229/argument-placement/functions-before.json),
both test requests stopped after running the original suite twice.
With the graph at `86176c10` the first example asked for a different
instruction. The second established a relation. The graph found the
one word that changed between instructions. It then verified that
both edits copied the previous parameter and its corresponding
keyword argument with that word substituted. Every other field and
syntax group had to survive the replay.

| New request after restart | Evidence supplied | Result |
| --- | --- | --- |
| `pass indent` on `display` | One new file | Asked for confirmation at line 1, column 1. Left the text unchanged. |
| Same request with `--target-site 1` | Confirmed function | Repeated `copies=1` as `indent=1` and added `indent=indent` to the call to `stamp`. |
| Repair the failing call to `display` | Same file and two tests | Recovered the same patch in six suite runs. Both checks and a withheld call with zero indentation passed. Two of those three failed before the edit. |
| Repair the failing call to `run_once` | Ozagia parent with the first teaching edit already in place, three checks | Six runs. The complete file matched `c9107397`. All four checks including the withheld one passed. |

The two repairs use `--compare-lessons --rejected-keyword`. Neither
the instruction nor the location was supplied in these comparisons.
The failing calls provided the new word. Both [the original teaching
order](../evaluation/reports/ocelot_native_20261229/argument-placement/functions-release.json)
and [the reverse order](../evaluation/reports/ocelot_native_20261229/argument-placement/functions-release-reverse.json)
produced identical patches. The prior run predates the extra
confirmation measurement.

The printing exercise was designed to require a fresh word and a
different kind of default. The worker reuses `baseline_ref` from
`dispatch_once`. See [both worker changes together](ocelot-sharing-a-keyword.md)
for the separate exercise that starts at the actual parent.

## Try it

Use the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises)
with a local Ozagia checkout containing both revisions. From the
Ocelot root, run

```bash
bash evaluation/repository_coding/history_demo.sh ../ozagia
```

The [demo](../evaluation/repository_coding/history_demo.sh) now
[teaches directly from the two commits](ocelot-teaching-from-history.md).
It starts a new CLI process between examples and again before each
query, compares both previews and tests a copy. It prints the saved
lesson path. The input checkout is read only.

To regenerate [the two records](../evaluation/repository_coding/transfer/keyword_functions.py)
with the adapter, run

```bash
out=$(mktemp -d)
study=evaluation.repository_coding.transfer.keyword_functions
python -m "$study" ../ozagia "$out/functions-release.json"
python -m "$study" ../ozagia "$out/functions-release-reverse.json" --reverse
```

## Limits and controls

This relation covers a single top-level Python function per example
with one direct forwarding site. The graph considers up to 64
examples with at most 2,048 syntax fields on either side of each.
The instructor must isolate the function and name the change. The
graph can copy a literal default in this relation. An annotation
containing a call cannot travel, even with identical examples.
The [tests](../tests/test_practice_forwarding_migrated.py) also vary
the body, argument label, instruction, default, example order and
saved relation. A contradictory third demonstration withdraws the
relation. Changing the relation during any of the four verification
runs yields `stale` and no patch. The number of completed runs is
retained.

The [isolated runtime check](../evaluation/repository_coding/check_runtime.sh)
also teaches unequal functions with the seed authoring modules,
evaluation tools and separate editor absent. It reloads the lesson
and checks a two-function edit. The [independent library
results](ocelot-learning-argument-placement.md) remain separate.
