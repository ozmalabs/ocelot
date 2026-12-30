# Adding a check before a statement

31 December 2026. Start at `cb1f97f9`.
[Studio](ocelot-typed-source-edits.md#teaching-from-an-export)
`40e6a032` adds a validation and a comment before a conversion.
The original accepts a comparison that an overflowing number
turned into `null` during conversion. This is an inspected example.
The teacher will supply the exact validation and comment twice.
The task is to find the right operation in a much larger body
and keep its complete arguments. The graph must learn where
the addition goes. The compiler and project tests will check it.

## First attempt

In two short typed functions place both lines before
`const a=parseWorkspace(JSON.stringify(v));` and
`const b=parseWorkspace(JSON.stringify({items: v.rows, extra: []}));`
respectively. The target statement has 106 fields.

* Automatic teaching gave `need_unit`. Adding `--within` gave
  `need_grouped_record`.
* With `function_declaration.body/*` the graph learned a span
  starting at the opening brace. The full file stayed unchanged.
  Asking for a smaller match gave `need_grouped_record`.
* Teaching with that same unit and `--within` gave
  `need_complete_sequence`. The added comment occupies one token
  before the first group. Omitting the comment exposed the
  complete statement and gave `need_insertion_context`.

## Plan

```mermaid
flowchart TD
 A[One intact child with a variable inner group] --> B[Compare one addition before or after]
 B --> C[Require exact replay of all fields and groups]
 C --> D[Restart and try a larger collection of records]
 D --> E[Reject partial additions and ambiguous matches]
 E --> F[Try both directions on code and on other records]
 F --> G[Try the Studio file with just the new test]
 G --> H[Compile, check behavior and compare with history]
```

Reuse the [existing rule for two additions](ocelot-surrounding-edits.md).
Compare a single sibling placed on either side. When ordinary
alignment fails, check whether the old single child has the
same delimiters and survives in full. Require at least one
new complete group, no split groups, exact copies of everything
outside the change and a witness for the variable part. Check
that the graph preserves the larger child in its new surroundings
and refuses to apply the same addition twice.

## What changed

The [same graph terms](../scripts/practice_surround.py) allow one
side of an addition to be empty. Every nonempty side needs an
observed group. If ordinary alignment fails, the single child of
the original record can establish the delimiters. All groups must
lie inside those delimiters. Its complete copy must be unique and
the full revised group structure must replay. The graph uses the
same check while comparing candidate observation units. With
`--unit auto --within` it selected `function_declaration.body/*`
for these examples.

The first change copied a check twice if the same check had
different spacing, or if the comment was missing and the replacement
had more than 256 fields. It would also duplicate a lone comment.
The graph now compares each added sibling separately against the
other direct children, ignoring spacing only when deciding to
withhold. It also checks for the annotation on its own. These
checks can withhold intentional repetitions. They cannot identify
an equivalent calculation written with different tokens.

There are [22 checks](../tests/test_practice_surround_migrated.py)
for this family. They include JS and TS, short and long arguments,
a lost group, changed delimiters, missing and contradictory evidence
and a shipping log with parcels containing different numbers of
items. In that log withdrawing the contrary example restores the
prediction in both directions.

## Tested result on Studio

The [replay](../evaluation/repository_coding/transfer/typed_history.py)
teaches the two functions above, saves the graph, then loads it
anew for each case. Each trial builds with TypeScript 5.9.3 and
runs the three tests in `graph/tests/workspace-format.test.mjs`
with Node 26.13.1. [The observations](../evaluation/reports/ocelot_native_20261229/typescript-studio.json)
record all ten trials. There was no location or confirmation in
any tested request. With no tests the graph asked about the body
at 108:78. Confirming that body separately also worked.

| Input | Number of tests passing in each run | Preview |
| --- | --- | --- |
| Parent `792c2e98` and original tests | 3 | No change |
| Same code and regression test file | 2 → 3 | Add the two lines before the conversion |
| Second function after the target | 2 → 3 → 2 | Change only the first body |
| Second function before the target | 2 → 2 → 3 | Change only the second body |
| Completed file and regression test | 3 | No change |

All three previews applied independently and reproduced
`graph/src/workspace.ts` exactly with the extra function, where
present, untouched. Changed lines in this kind of preview identify
the enclosing body. The new lines begin at 113 in the original
file. This covers one file of a three-file commit. The exercise
provided the new workspace tests and omitted the browser change.
It does not demonstrate that Ocelot knows when a numeric value
would become null or that it could have written the tests.

Use a disposable environment and a trusted clone. Installation
and execution are separate. From the Ocelot root run

```sh
out=$(mktemp -d)
git -C ../ozmastudio archive 792c2e98 graph/package.json graph/package-lock.json | tar -xf - -C "$out"
(cd "$out/graph" && npm ci --ignore-scripts --no-audit --no-fund)
OZMA_NO_LLM=1 python -m evaluation.repository_coding.transfer.typed_history \
  --studio ../ozmastudio "$out/graph/node_modules" "$out/result.json"
```
