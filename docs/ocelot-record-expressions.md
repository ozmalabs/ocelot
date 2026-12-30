# Learning to read a record from examples

30 December 2026. Start with the graph at `5350dfa6`. It can
[learn to select a column](ocelot-collection-examples.md) in
a sequence of values, positionally unpacked rows or two parallel
lists. The native runtime also supports `DictGet`. A lookup in a
Python dictionary requires a contract that the key exists.

## Why this change

I counted list comprehensions and generator expressions in the
five [pinned projects](ocelot-call-history.md). Parse regular
`.py` files up to 512 KiB. For this count require one generator,
a name as its target, and a result expression that subscripts
that same name with a literal string. Count the subset without
a filter and the subset of those with a bare name as the input.

| Project | All such expressions | Unfiltered lists | Of those, named input | Unfiltered generators | Of those, named input |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ozagia | 1,382 | 904 | 296 | 250 | 184 |
| Ozma | 341 | 207 | 76 | 75 | 49 |
| SDK | 161 | 113 | 30 | 20 | 11 |
| OzmaOS | 20 | 14 | 5 | 3 | 1 |
| Studio | 3 | 2 | 1 | 1 | 1 |

These 1,907 occurrences measure the shape of existing source.
The count says nothing about how often a developer needs help or
whether each expression meets the learner's contract.

[Interactive Program Synthesis](https://www.microsoft.com/en-us/research/publication/interactive-program-synthesis/)
uses interaction to resolve incomplete specifications. Here a
single record can distinguish two keys that agree on every example.
[TestSuiteBench](https://arxiv.org/abs/2610.13065) measures test
strength with changed implementations. We'll try incorrect keys,
a wrong boundary and the loss of repeated elements in addition
to checking the intended program.

## Plan

```mermaid
flowchart LR
 A[Observe complete records] --> B[Compare keys and optional filters]
 B --> C{One explanation}
 C -->|Several| D[Ask about a distinguishing input]
 D --> E[Reload with the answer]
 E --> B
 C -->|Yes| F[Write the expression in the graph]
 F --> G[Read the proposed source back]
 G --> H[Evaluate on every labelled example]
 H --> I[Preview the checked change]
 I --> J[Compare new inputs and the project tests]
```

1. Accept a sequence of plain records with a common typed schema
   and one variable name. Start with one to three fields and the
   same sizes and limits as the positional exercise. Preserve
   existing modes. Require a known key on every row. Keep the
   general Python reader's rejection of arbitrary subscripts.
2. Use the existing projection, comparison and question rules.
   Check disagreement, reordered keys, repeated rows, empty
   results, answering after restart, a second caller and stale
   evidence. Try other domains with new names and data.
3. In the inspected Ozagia revision `1b954697`, replace the return
   expression of `_task_ids` with `[]`. Give example inputs and
   outputs with three candidate text keys. Restore the full
   file by applying the proposed patch independently. Compare
   exact bytes and run the trusted test module on isolated copies
   with the empty, proposed and incorrect implementations. Supply
   all other changes. Report this as a guided exercise.

## First project result

At `cf12fa7f` the graph chose `task["id"]` from three fields and
restored the return expression of `_task_ids` exactly. Six of
36 tests failed with `[]`. All passed with the learnt expression.
Choosing either of the other keys failed six tests. The two
teaching examples and the rest of the source came from the
evaluator. This is one expression in a known location.

## Extension to lookups

In the same file `_tasks_by_id` takes the same input but returns
a dictionary. The graph already has `Fold`, `MkDict` and
`DictMerge`. I checked that the last record with a repeated key
wins, including after storing and reloading the program as graph
nodes. Comparison is by dictionary contents. Dictionary iteration
order and Python object identity fall outside this contract.

1. Give both helpers the same input schema. Let examples distinguish
   lists from dictionaries, the key from the value and the full
   record from one of its fields. Allow the same integer filters.
   Use text keys so the questions and answers survive JSON.
2. Reuse the question, confirmation and recall paths. Test repeated
   keys, fresh rows, empty inputs, disagreements and the effect of
   removing a confirmed operand. Check that unrelated Python
   expressions retain the same reader restrictions.
3. Starting with both expressions blank, apply both proposals and
   compare the entire file and project test results. Keep the
   checks for each helper alone. Change one key at a time and
   compare on new repeated and reordered records.

## Try an ambiguous lookup

Run the following in Bash at the Ocelot root with the
[existing substrate](ocelot-integration-review.md#check-the-runtime-in-isolation).
The examples describe an index of books. Both fields agree in
every row, so either could be its key. The graph considers eight
expressions. Two of them explain both examples. It asks about
a new book with different values for the two fields. The final
command answers with the **whole dictionary** keyed by ISBN.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
demo="$(mktemp -d)"
mkdir "$demo/src"
printf 'def index(books):\n    return {}\n' > "$demo/src/shop.py"
cat > "$demo/examples.json" <<'EOF'
{
  "name": "index",
  "parameters": ["books"],
  "collection": {"record": "book", "fields": [["title", "text"], ["isbn", "text"]]},
  "examples": [
    {"inputs": {"books": [{"title": "lake", "isbn": "lake"}]},
     "output": {"lake": {"title": "lake", "isbn": "lake"}}},
    {"inputs": {"books": [{"title": "bay", "isbn": "bay"}]},
     "output": {"bay": {"title": "bay", "isbn": "bay"}}}
  ]
}
EOF
cli=(python -m scripts.ocelot_code --file shop.py --root "$demo/src" --explain)
"${cli[@]}" --learn-function "$demo/examples.json" --json \
    --save-session "$demo/ask" > "$demo/trial" || test "$?" = 2
request="$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' < "$demo/trial")"
"${cli[@]}" --load-session "$demo/ask" --save-session "$demo/draft" --answer-function "$request" \
    '{"isbn":{"title":"title","isbn":"isbn"}}'
```

The first command to Ocelot exits with status 2 and leaves the
file untouched. The second previews the following change.

```diff
 def index(books):
-    return {}
+    return {book["isbn"]: book for book in books}
```

The result is a draft. Supply two more examples to confirm the
choice, including a repeated key. Keep this Bash session open and
try a new calling context.

```bash
lesson="$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$demo/trial")"
cat > "$demo/checks.json" <<'EOF'
{
  "examples": [
    {"inputs":{"books":[]}, "output":{}},
    {"inputs":{"books":[{"title":"old","isbn":"k"},{"title":"new","isbn":"k"}]},
     "output":{"k":{"title":"new","isbn":"k"}}}
  ]
}
EOF
"${cli[@]}" --load-session "$demo/draft" --lesson "$lesson" \
    --learn-function "$demo/checks.json" --save-session "$demo/confirmed"
printf 'def browse(shop):\n    return index(shop.stock)\n' > "$demo/src/page.py"
python -m scripts.ocelot_code --root "$demo/src" --file page.py --target-site 2 \
    --load-session "$demo/confirmed" --recall-function "$lesson"
```

The graph rechecks all five observations (including your answer),
then substitutes `shop.stock` for `books` in the learnt expression.

```diff
 def browse(shop):
-    return index(shop.stock)
+    return {book["isbn"]: book for book in shop.stock}
```

A confirmed comprehension can replace a specified call. It cannot
yet join the vocabulary of reusable arithmetic subroutines.

## What the graph learnt

The [collection rules](../scripts/practice_collections.py) apply
the same optional comparison to list and dictionary results.
A projection specifies the value field and, for a dictionary,
the key field. Omitting the value field in a dictionary returns
the whole row. The graph retains the comparisons and column
names for a new call. It verifies the proposed text by evaluating
a [second translation](../domains/ast_to_term.py) on the examples.
The [input adapter](../domains/practice_collections.py) checks
keys, types and bounds. No new operation was added to the engine.

This first experiment declared a single record variable and one to
three fields. The [follow-up](ocelot-record-shapes.md#teach-with-records-alone)
learns up to five fields, including arrays of strings. Use a different name for each parameter and field.
All input dictionaries have those exact keys. A field can be a
printable string of up to 128 bytes or an integer of magnitude
below 2³¹. Dictionary results have text keys. The optional filter
compares one integer field with another or with an extra integer
argument. A complete input or output has up to 32 rows. Keep
the same container type across examples. For tuples use the
existing `"tuple": true` setting and supply arrays in JSON.

[Mapping tests](../tests/test_practice_record_mappings_migrated.py)
cover a changed value, different key order, two ambiguous keys,
a tie at the filter boundary, a stale question, a new calling
context, a contradiction, a missing operand and a changed
translation. They also check that the general reader still refuses
this syntax without a declared record.

## Two expressions restored

The [isolated replay](../evaluation/repository_coding/record_functions.py)
at `a1172c2a` starts with both helpers blank. Give the same two
input lists to each function. The labels for one are lists of
identifiers. For the other they are dictionaries of records.
Fifteen expressions fit the schema for each helper, and exactly
one fit the examples each time. Check three fresh inputs
(an empty sequence and a repeated identifier in both directions).
Reload the confirmed lessons, apply the two preview patches to a
temporary copy and compare the entire module to its original bytes.

| Implementation | Ozagia failures out of 36 | Extra failures out of 2 |
| --- | ---: | ---: |
| Both empty | 6 | 2 |
| Empty sequence helper only | 6 | 1 |
| Empty lookup helper only | 3 | 1 |
| Sequence using either other key | 6 | 1 |
| Lookup using either other key or only the phase as its value | 3 | 1 |
| Sequence discards repeated identifiers | 0 | 1 |
| Lookup retains the first matching record | 0 | 1 |
| Both learnt expressions | 0 | 0 |

The two extra checks use five fields and tuple dependencies as in
the project. In this first replay the learner saw only three text fields. The generated
Python works on records with further keys. These results measure
the expressions in a supplied module. They leave finding the
functions, choosing the examples and implementing the rest of
the change to the instructor.

[Recorded outcomes](../evaluation/reports/ocelot_native_20261229/record-functions.json) include the commit,
patch digests and all controls. To rerun against a trusted history
with the usual Ocelot environment and a new output path, run

```bash
python -m evaluation.repository_coding.record_functions ../ozagia "$demo/results.json" --check
```
