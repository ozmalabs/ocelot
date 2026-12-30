# Using a confirmed calculation at a new site

30 December 2026. Start at `7104fd62`.

In the [SDK exercise](ocelot-in-context.md#sdk-results), one
answer about equality resolved an ambiguity. An independent
observation can then confirm the result. Why should an instructor
have to label another case at every new use?

[XRepoSkill](https://arxiv.org/abs/2609.36807) compares successful
and unsuccessful executions and checks whether a behaviour recurs
across repositories. [The procedural memory study](https://arxiv.org/abs/2606.23127)
distinguishes learning on one task from transfer to another.
Use these distinctions to test the [existing learned functions](ocelot-learned-functions.md).
Reusing a program with different data is a limited claim. A
teacher choosing its name and arguments already supplies much of
the solution.

## Baseline

Teach the three cases for `select` in the
[collection tests](../tests/test_practice_collections_migrated.py)
and confirm it on `(["r","s"], [2,1], 1) → ["s"]`. The graph
tests 14 candidates and reports `confirmed`. At another call the
adapter rejects zero examples. Repeating a label returns
`need_new_input`. Giving it one new labelled case produces a
preview and tests all 14 candidates again.

## Plan

```mermaid
flowchart TD
 A[Learn and confirm a function] --> B[Save the graph and restart]
 B --> C[Observe a new file and request the lesson]
 C --> D[Check current evidence, dependencies and input bindings]
 D --> E[Bind the confirmed expression to its new operands]
 E --> F[Run its saved examples again and reparse the new expression]
 F --> G[Compare the learned and emitted programs]
 G --> H[Recheck the evidence before preview]
 H --> I[Check changed inputs, lost confirmations and conflicting examples]
 H --> J[Measure fresh labels, candidate search and behaviour]
```

Keep the search and confirmation rules intact. Recall must still
work when the search rules are removed. Removing the recall rule
must prevent a proposal. Keep the previous confirmation current
and verify that recall cannot manufacture an example or promote a
draft. Compare the same confirmed behaviour across new argument
names. Include a task that requires the opposite boundary. Count
any unwanted change and record exactly what the instructor had to
supply.

## Try a second caller

Use the [usual setup](ocelot-coding-ability.md#learn-from-a-working-edit).
Three examples teach an inclusive comparison and a fourth
confirms it. The last command supplies only a saved lesson, a file
and the location of a missing expression. The marker is an
unbound name with positional arguments.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
mkdir "$work/repo"
cat > "$work/learn.json" <<'JSON'
{
  "name": "select",
  "parameters": ["labels", "ends", "limit"],
  "collection": {"fields": [["item", "text"], ["end", "integer"]], "zipped": true, "tuple": true},
  "examples": [
    {"inputs":{"labels":["x","y","z"],"ends":[1,5,8],"limit":4},"output":["x"]},
    {"inputs":{"labels":["p","q","r"],"ends":[12,-1,2],"limit":3},"output":["q","r"]},
    {"inputs":{"labels":["a","a","b","c"],"ends":[3,4,1,3],"limit":3},"output":["a","b","c"]}
  ]
}
JSON
cat > "$work/new.json" <<'JSON'
{"examples":[{"inputs":{"labels":["r","s"],"ends":[2,1],"limit":1},"output":["s"]}]}
JSON
run=(python -m scripts.ocelot_code --root "$work/repo")
"${run[@]}" --learn-function "$work/learn.json" --save-session "$work/draft" --json > "$work/first.json"
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/first.json")
"${run[@]}" --load-session "$work/draft" --lesson "$lesson" --learn-function "$work/new.json" \
  --save-session "$work/confirmed"
printf 'def available(shelf, counts, cap):\n    return select(shelf.names, counts, cap)\n' > "$work/repo/stock.py"
"${run[@]}" --load-session "$work/confirmed" --recall-function "$lesson" --file stock.py --target-site 2
```

The preview replaces the marker with
`tuple(item for item, end in zip(shelf.names, counts) if end <= cap)`.
The output file stays unchanged. The same API is available as
`world.recall_function(lesson_id, path=..., working=..., target_site=...)`.
Omit the file to inspect the function by itself. Use the name and
parameters from the original lesson to repair an existing return.
For a plain predicate, select a condition with `--target-site`.
Comparisons involving measured values and searches that required
observed behaviour need fresh readings.

[The graph](../scripts/gen_function_practice_seed.py) checks the
current confirmation, dependencies, bindings and old examples
before issuing a preview. For [a collection](../scripts/practice_collections.py)
it retains the field, comparator and position of the limit parameter.
The reader translates the new operands back to their formal
positions. A different expression, a capture or a missing local
withholds the patch. The JSON result identifies the original
confirmation in `previous_request`. A use can never add evidence
to a lesson. `reusable` refers specifically to admission as a
helper in the scalar search vocabulary. A collection can be
confirmed and recalled without entering that vocabulary.

The [tests](../tests/test_function_recall_migrated.py) remove each
necessary rule, both search rules, a dependency and the original
confirmation. They also change the program, the observations and
the new site. The [component probe](../scripts/measure_ocelot_utilisation.py)
now checks a new call and runs its graph on further arguments.

## Results on the new callers

[All 2,720 trials](../evaluation/reports/ocelot_native_20261229/function-recall.json) reused a
confirmed function after a restart with the two candidate search
rules removed. The [evaluator](../evaluation/repository_coding/function_recall.py)
changes the parameter names, reverses the order of arguments in the
surrounding function and checks the application against an independent
implementation of each expression. These are [50 supported
layouts](ocelot-collection-examples.md), both list and tuple
forms, and all permitted projections and comparisons. Some programs
are equivalent on every input. This is a closed set of generated
edits. The runs at `4ba96c3b` and `1cc44003` produced identical
reports.

* Initial teaching used 34,390 examples and 2,720 further
  confirmations. Search at the confirmation step tried 190,540
  candidates across the trials.
* Transfer needed the lesson ID, an explicit marker and an address.
  There were zero new labels and zero candidates enumerated.
  The graph checked all 37,110 saved examples again.
* Six more inputs per caller gave 16,320 matches in native
  execution and 16,320 in the patched Python, including unequal
  sequence lengths, duplicate elements and empty results.

For [the SDK exercise](ocelot-in-context.md#sdk-results), each
teacher started with the same two examples, answered a question
about equality and confirmed the intended behaviour on a new input.
They gave the saved program and the same marked call on line 301
to the reloaded agent. Only the expression was missing.

| Lesson | Unseen inputs matching its own rule | Result on the 12 SDK tests |
| --- | ---: | --- |
| Include equality | 256/256 | Passed |
| Exclude equality | 256/256 | Six failing subtests |

**The strict rule produced an unwanted edit for this caller.**
The rule itself matched the examples. Fresh evidence about the
new caller is still needed to determine whether it should be
used there. The SDK snapshot was already known to the developer.
The [storage comparison](ocelot-recall-cost.md#result) checks
what remains after repeated uses.

To reproduce, use the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises).
Omit `--check` to skip running the SDK variants. Both modes test
the fixed generated programs.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.function_recall ../ozma-sdk "$out/replay.json" --check
cmp "$out/replay.json" evaluation/reports/ocelot_native_20261229/function-recall.json
```
