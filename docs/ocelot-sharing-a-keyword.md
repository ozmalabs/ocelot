# Can one learned change cover two failing calls?

31 December 2026. The [worker exercise](ocelot-forward-a-keyword.md)
took two ordered requests. With the same four demonstrations and
both tests from the start, the [first measurement](../evaluation/reports/ocelot_native_20261229/keyword-history/together-start.json)
found two failures twice and released nothing. The existing single
declaration policy was doing its job. Can we remove the instructor's
choice of order while keeping the policy available?

[HUNK4J](https://arxiv.org/abs/2506.04418) separates variation among
edits from the distance between them. [Harnessing Evolution for
Multi-Hunk Program Repair](https://arxiv.org/abs/1906.08903) studies
the special case in which several sites need a similar change.
Here a pair of independently observed rejections can explain **why**
to consider two declarations. A similar-looking third function
supplies no such evidence. Test necessity by removing each part,
following the idea of [isolating a failure-inducing difference](https://www.st.cs.uni-saarland.de/publications/files/zeller-tse-2002.pdf).
With two candidates we can measure the entire subset table.

## Experiment

```mermaid
flowchart TD
 A[Reuse the frozen worker and two requests as controls] --> B[Ask for both behaviors at once]
 B --> C[Repeat each original call observation]
 C --> D[Bind one new name to two distinct declarations]
 D --> E[Require one demonstrated relation to fit each declaration]
 E --> F[Reserve the cost before trying changes]
 F --> G[Test original and both single changes]
 G --> H[If both singles fail test their union]
 H --> I[Repeat and compare every reading]
 I --> J[Compare held behavior and original project tests]
```

* Use a separate opt-in on one Python file. Preserve the single
  keyword path, ordinary reached sites and ambiguous duplicate
  instructions. Refuse different names, missing evidence, three
  declarations, duplicate syntax matches or a partial fit.
* Do not have a wrapper rewrite code, sort the tasks or combine two
  returned patches. Reuse the graph's existing placement comparison
  and rendering checks. Require exactly one target per observation
  and no other places in a preview.
* At ten suite runs per winning comparison, two observe the
  unchanged source. Each pass then has a baseline, two singles
  and one pair. Withhold if the budget cannot cover all matching
  operations. Withhold if one site alone is sufficient, the pair
  fails a previous test or repeats disagree.
* Check on a new synthetic example with another similar function,
  then on the same exposed Ozagia parent. Keep the new behavior of
  the executor out of the search. Freeze the candidate before
  comparing the whole file and running the real project's tests.
  Score this as instruction following on a known exercise.

## Result

The [single request](../evaluation/reports/ocelot_native_20261229/keyword-history/joint-worker.json)
selected `relay baseline_ref` once for the pair. It reproduced all
bytes of Ozagia `c9107397` in **10 suite runs** with four unrelated
training examples. Neither the changed functions nor their order
were supplied to the learner. The instructor supplied the file,
a trusted suite and the requirement for two rejections of one
keyword.

| Subset of proposed edits | Failed dispatch check | Failed outer worker check |
| --- | --- | --- |
| Neither | Yes | Yes |
| Only dispatch | No | Yes |
| Only the outer worker | Yes | Yes |
| Both | No | No |

Two shared readings preceded two identical passes over the table.
The old behavior passed in every cell. Discarding the outer edit
because it made no progress alone would have lost the repair.
The four behavioral checks, including the held check, passed on the
result. The candidate and the two-request solution were identical.
All 214 existing outcome tests passed on the parent and on its
patched copy. This measures a specific known change after teaching.
It says little about which suite to write or how to discover an
unknown operation.

The [command-line checks](../tests/test_practice_forwarding_migrated.py)
put a similar third function before the two implicated ones and
swapped the order of the pair. One window matched an exact lesson,
the other needed transfer over extra statements. The third stayed
intact. The [comparison tests](../tests/test_practice_keywords_migrated.py)
also cover two competing operations. With budget 17 the comparison
stopped after reading the original twice. With 18 it could compare
both. If an individual change passes, `single_suffices` asks for
review and keeps the pair private.

## Use the joint comparison

Give the test runner trusted code in an isolated checkout. The
session should contain examples of the same edit with different
instruction words. Both rejections must be visible in separate
failed checks. Use `--rejected-keyword` instead for a single target.
The commands preview changes on stdout and leave the source intact.

```bash
python -m scripts.ocelot_code --root example --file target.py \
  --load-session lessons --compare-lessons --joint-keyword \
  --test-edits test_posting.py --trial-budget 18 --explain
```

To [repeat the worker comparison](ocelot-forward-a-keyword.md#reproduce-locally)
add `--joint` to the `keyword_worker` command in a fresh output
directory. The graph admits exactly two distinct module functions
in one Python file. It will not silently extend a normal single
declaration request. It does not infer a dependency from function
names or presentation order.
