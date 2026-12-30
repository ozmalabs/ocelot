# Learning which fields exist

30 December 2026. Start with `11f7f510`. The [two Ozagia
helpers](ocelot-record-expressions.md#two-expressions-restored)
were taught with three fields. In the project, `decompose_roadmap`
returns five, including a sequence of dependencies. The earlier
exercise supplied the names and types of the three candidate
fields. Can the same agent learn directly from full records with
no field declarations?

[Reducing Ambiguity in JSON Schema Discovery](https://odin.cse.buffalo.edu/papers/2021/submitted/SIGMOD-Jxplain.pdf)
explains why a sample alone cannot determine the intended schema
unambiguously. In particular, absent keys may reflect optional
properties or a different record type. Use a narrow contract for
this experiment. Every row must agree on its keys and types. Treat
a missing key or a changed type as a reason to stop and ask for
consistent inputs. Only claim what was observed.

## Plan

```mermaid
flowchart LR
 A[Read examples] --> B[Observe types on each row]
 B --> C{One consistent shape}
 C -->|No| D[Report why the evidence is insufficient]
 C -->|Yes| E[Save the fields with the lesson]
 E --> F[Use the existing search and questions]
 F --> G[Read the proposed code back]
 G --> H[Challenge with fresh full records]
 H --> I[Repeat the Ozagia comparison]
```

1. Keep the variable name and optional tuple setting as instructions.
   When the fields are omitted, translate the observed key and type
   pairs on each row. Use a graph rule to check agreement despite
   reordering. Do not use labels or hypothetical probes to supply a
   missing field. Once learnt, check answers, probes and new evidence
   against the same schema. Keep explicit declarations available.
2. Extend the record contract to five fields including arrays of short
   strings in JSON. Preserve the complete record in a dictionary
   comprehension. Check filters, repeated IDs, question generation,
   reloading, changing a type and changing a key.
3. Unpack Ozagia `1b954697` in a disposable directory. Obtain examples
   from its own roadmap code using a separate process. Teach the two
   expressions without supplying fields. Check that full records with
   different dependency chains work on further examples. Compare the
   patches and the unchanged project checks to the three-field result.
   Keep the existing score for independent issue resolution separate.

## Teach with records alone

In the [lookup walkthrough](ocelot-record-expressions.md#try-an-ambiguous-lookup),
replace the collection declaration with this line and keep the
same examples.

```text
"collection": {"record": "book"},
```

Use `--explain` to see the fields the agent inferred. With
`--json` they appear under `collection.fields`. Leave out `fields`
to learn from the first set of examples. Supply it explicitly if
there are no records to inspect. An empty example does not disqualify
other examples with rows.

A record has one to five distinct keys. Use at most three integer
fields. Other fields can hold printable text or a JSON array of
up to 32 such strings (`strings`). Arrays can be empty. The other
[size and type limits](ocelot-record-expressions.md#what-the-graph-learnt)
still apply. A change to a field name or type requires a new lesson.
There is no inference about optional keys or arbitrary nested JSON.

The [adapter](../domains/practice_collections.py) reports the type
of each key in each input record. The [graph](../scripts/practice_collections.py)
checks agreement, orders the fields and returns the result for
parsing the return site. The transient observation is removed.
The saved learner keeps the resolved schema, independent of
the order of the original keys. In the [activity check](../tests/test_ocelot_utilisation_audit.py),
removing the rule `function_record_shape` blocked a fresh attempt
to learn the schema. Learning with explicit columns still worked.

## Result at `a93ce630`

The earlier command stopped at validation when only the record
variable was supplied. The new [replay](../evaluation/repository_coding/record_functions.py)
uses two teaching conditions. Both supply the same file with
the same two missing expressions. Both ask the graph to learn one
helper at a time, check it and reload it before applying its patch.

| What varied | Explicit fields | Observed fields |
| --- | --- | --- |
| Label source | Hand-labelled pairs | Reference helpers on real roadmap results |
| Supplied field names and types | 3 | 0 |
| Fields in each input | 3 | 5 |
| Number of rows per teaching example | 2, 1 | 3, 6 |
| Compatible expressions after observing labels | 1 of 15 | 1 of 29 |
| Further examples per function | 3 | 4 |

The new grader runs Ozagia in a separate process. It supplies the
input and output values of `_task_ids` and `_tasks_by_id`. The
student sees no original implementation of either helper in its
teaching examples. The extra checks use a nine-task roadmap with
two dependencies, an empty sequence, and ten rows with a repeated
ID in both orders. Tuples cross this JSON interface as arrays.

Each [patch digest](../evaluation/reports/ocelot_native_20261229/record-functions.json) matched across the two
runs. Both restored the same file byte for byte. All 36 project
checks and two additional checks passed. The two specific changes
to duplicate handling [still passed the project tests alone](ocelot-record-expressions.md#two-expressions-restored).
A reference implementation supplied the behaviour in the second
run. This exercise measures whether the graph can express that
behaviour from examples. Discovering the intended behaviour of
a new feature remains a separate problem.
