# Learning which items to keep

30 December 2026. Start at `6c260d7a`.

The SDK's `f2a1d561` adds a check that lists the layouts
which finish within each limit. The name and the measured end
position come from separate sequences. An earlier Ocelot
[function lesson](ocelot-guard-examples.md) can learn a comparison
of two integers. Can a teacher instead show the lists of results,
leaving Ocelot to work out what to compare and what to return?

## Why this experiment

[LambdaBeam](https://arxiv.org/abs/2306.02049) studies synthesis
that composes functions over lists. [AbstractBeam](https://arxiv.org/abs/2405.17514)
investigates reuse of recurring pieces of programs.
[Solver-Aware Decompositions](https://arxiv.org/abs/2608.03461)
asks whether the subproblems chosen in a decomposition suit the
solver. Those systems use learned search or decomposition. Here
we can reuse the existing comparison search, list operations
and Python reader. An experiment with the current runtime already
read and executed a filtered list comprehension with repeated
values and an inclusive boundary.

The first test is whether we can solve the problem without
providing a true or false label for every individual item. A
repeated value may stand for several rows. Reconstructing a mask
by looking up values in the desired result would give incorrect
answers. Compare **whole ordered outputs**, including duplicates.

## Plan

```mermaid
flowchart TD
 A[Give input names, field types and example outputs] --> B[Observe rows of one collection or two zipped inputs]
 B --> C[Try returning each field with and without each available comparison]
 C --> D[Evaluate whole outputs in the graph]
 D --> E{One program accounts for all observations}
 E -->|Several| F[Ask about an input where predictions differ]
 F --> G[Check the answer against its original question]
 G --> D
 E -->|None| H[Withhold]
 E -->|One| I[Write a Python comprehension]
 I --> J[Read it back and run the native terms]
 J --> K[Check the draft with new inputs and an independent Python run]
```

1. Bound the first language to projecting one field and optionally
   filtering rows with one integer comparison. The teacher gives
   the input layout, names and result container. Use Python's
   shorter-input rule for paired sequences. Keep the graph
   responsible for the search, questions and selection.
2. Parse the proposed source using the existing AST reader.
   Check the program on each supplied input and compare it with
   the selected behaviour before showing an edit. Retain a saved
   question only for its original task and source. Test missing
   rules, contradictory labels, duplicate data, length differences,
   builtin shadowing and a changed function after restart.
3. Exercise the SDK example with new lengths, ties and changed
   order. Try a different domain with records in one table.
   Measure the effect of removing boundary evidence, including
   repeated field values. Test the generated Python against an
   independent computation on fresh inputs. Report what is still
   missing from the full historical change.

## Try a question

Run this from the Ocelot root with the existing runtime. Ocelot
can produce a standalone function or preview a change to one
return expression. Here, the function already exists in a
temporary file.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
mkdir "$work/src"
printf 'def finished(labels, sizes, cap):\n    return ()\n' > "$work/src/items.py"
cat > "$work/examples.json" <<'EOF'
{
  "name": "finished",
  "parameters": ["labels", "sizes", "cap"],
  "collection": {
    "fields": [["label", "text"], ["size", "integer"]],
    "zipped": true,
    "tuple": true
  },
  "examples": [
    {"inputs": {"labels": ["bay", "oak", "fir"], "sizes": [3, 8, 17], "cap": 6}, "output": ["bay"]},
    {"inputs": {"labels": ["yew", "gum", "elm"], "sizes": [8, 1, 3], "cap": 5}, "output": ["gum", "elm"]}
  ]
}
EOF
cli=(python -m scripts.ocelot_code --root "$work/src" --file items.py --explain)
"${cli[@]}" --learn-function "$work/examples.json" --json \
  --save-session "$work/lesson" > "$work/result.json" || test $? = 2
python -c 'import json,sys; print(json.load(sys.stdin)["question"])' < "$work/result.json"
request="$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' < "$work/result.json")"
```

The limit is 3 and the first size is 3. Both strict and inclusive
comparisons explain the observations. Give the entire desired
output for the question. To keep the item on equality, run

```bash
"${cli[@]}" --load-session "$work/lesson" --answer-function "$request" '["bay"]'
cat "$work/src/items.py"
```

The patch uses `size <= cap`. Answering `'[]'` on the original saved
question gives `size < cap`. Neither command applies the patch.
For a single table, omit `zipped` and supply a list of rows for
the first argument. With one field, supply a flat list. The
remaining parameters are integer limits. Omit `tuple` for list
results. The [adapter](../domains/practice_collections.py) checks
the declared types, up to three function parameters, one to three
fields, and at most 32 examples of at most 32 items each. Supply
at least two different inputs. An optional `probes` array limits
questions to those inputs. An empty array suppresses questions.

## Results

In the [first run](../evaluation/reports/ocelot_native_20261229/collection-examples-first.json), Ocelot asked about the tie
in four of six orderings of three demonstrations. When the first
input was empty, there were no observed values in that table to
try as limits. An inventory problem comparing available stock
with quantity requested also gave no question. A teacher could
supply one row with equal counts and get a correct answer.

The [graph](../scripts/practice_collections.py) now also tries a
single row with distinct names for text fields and every assignment
of zero and one to integer inputs, at most 32 rows. It asks only
where the remaining programs disagree. On [replay](../evaluation/reports/ocelot_native_20261229/collection-examples.json),
it asked about the boundary in all six orders and in the inventory
case. The latter produced the same rule with a teacher's question
and the graph's own question.

The SDK exercise replaces one expression in an **already written**
test with a call to an empty helper. Ocelot receives two examples
with unrelated values, the signature, field types, result container
and path. It considers 14 possibilities and leaves two. Save the
question, restart, then try each answer separately.

| Answer | SDK module at `f2a1d561` | Extra inputs matching the chosen meaning, graph and emitted Python |
| --- | --- | --- |
| Empty helper | Six failing subtests | Not evaluated |
| Omit equal items | Six failing subtests | 256 of 256 |
| Keep equal items | All 12 tests passed | 256 of 256 |
| Inventory, keep equality | Separate task | 256 of 256 |

The strict variant worked as taught and violated the SDK contract.
The comparison depends on the teacher. The exercise leaves the test
loops, setup, assertions and documentation to a person. A draft can
be checked on further inputs after restart. It cannot yet serve as a
scalar operation in another learned calculation.

## How discriminating are the questions?

The [independent check](../evaluation/repository_coding/collection_orders.py) ranged over
50 input layouts. With `k` integer positions, assigning ranks
from zero to `k - 1` covers all ties and strict orderings. We use
at least two values. Text fields can be projected but never
compared, so use one distinct spelling per field. An empty input
always projects to an empty output. For nonempty inputs, the
programs act independently on each row and concatenate the
results in order. A single row suffices to witness disagreement.

The [counts](../evaluation/reports/ocelot_native_20261229/collection-orders.json) at `5fe95b8d` show that
300 graph-generated questions separated the same programs as
4,821 rank assignments. The 1,360 programs gave 1,337 distinct
behaviours summed across layouts. All 23 duplicates involved
projecting either of two fields required to be equal. We keep
the left field for that case.

For each program, teach both list and tuple output to fresh
sessions using the full set of questions as labelled examples.
Add an empty input when there is only one question. All 2,720
sessions produced a unique checked draft. Each passed six extra
native checks including an empty result and repeated rows.
This tests identification given sufficient examples. It says
nothing about learning an unknown type, an additional comparison
or an operation outside the grammar. The graph may need further
answers and withholds a lesson exceeding 32 observations.

To reproduce, use the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises)
and new output paths. The first command executes the trusted SDK
snapshot and the reviewed comparison variants in a temporary tree.

```bash
python -m evaluation.repository_coding.collection_examples ../ozma-sdk "$work/sdk.json"
python -m evaluation.repository_coding.collection_orders "$work/orders.json"
```
