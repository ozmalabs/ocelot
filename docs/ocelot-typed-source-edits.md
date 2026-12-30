# Applying a lesson to TypeScript and TSX

31 December 2026. At `2878bb5d` the project already requests
the TypeScript tree-sitter package. Neither parser is wired to
the [practice reader](../domains/code_practice.py). The questions
here concern transfer and the cost of instruction.

## Plan

```mermaid
flowchart TD
 A[Read two more grammars] --> B[Reuse the existing graph unchanged]
 B --> C[Teach two short examples and restart]
 C --> D[Try the complete SDK file with no location]
 D --> E[Compare bytes, compile and run the upstream tests]
 A --> F[Try teaching an exported declaration from history]
 F --> G[Check a changed wrapper, duplicate and nested definitions]
 G --> H[Move the target and try the lesson in JSX markup]
 E --> I[Check changed answers and previously unsupported cases]
 H --> I
```

Use Ozma SDK `e7dc8c0c` as an inspected development example.
Its parent `2b97c357` with just the new test module compiled,
then passed 87 of 88 TypeScript tests. Only the successful JSON
media type case failed. The test file and desired implementation
are known to the instructor. Supply the algorithm in examples
which normalize a field from a different object. Vary the field
and separator. Keep the SDK source out of the lesson. Never pass
the answer to recall. Try automatic selection, then record any
extra grammar or location information required. Check unrelated
inputs, a repeated request and the effect of the changed logic.

Keep historical inventories, index contents and editor suffixes
unchanged. Use the actual TypeScript grammar for type syntax and
the TSX grammar for markup. A syntax reading alone makes no claim
about TypeScript types or bindings.

## First transfer

At `a1952a26`, teaching from two whole TypeScript functions with
`--unit auto` alone returned `need_unit`. With `--within` the
same graph chose `binary_expression/*`. It recognized a single
comparison at `87:13` in `typescript/src/web-service.ts`. Confirming
that address yielded the entire implementation file byte for byte.
The graph preserved the header name, separator, comparison and
exception. Repeating the edit left the result alone.

Next I supplied a trusted checker via the existing world adapter
API. With no location, the graph requested two full suite runs
and selected the same patch. Adding another plausible comparison
led to three runs. The alternative alone left the failure unchanged.
These experiments used Node 26.13.1 and TypeScript 5.9.3.

## Make the check reusable

1. Reuse the [Node test runner](https://nodejs.org/api/test.html#test-reporters)
   JUnit output. Keep the reader independent of case names and expected
   results. Preserve file and occurrence identity when titles repeat.
   Refuse an incomplete test report, a skipped test, an unreadable
   module or a changed test population.
2. Wire the same reader to `--test-edits` for trusted self-contained
   Node tests. Give it only the selected files and tests in a new
   temporary directory per run. Keep the graph responsible for which
   proposals to try and which outcomes justify a preview.
3. Keep the SDK build as a separate reproducible experiment. It
   needs dependencies, schemas, compilation and other project files.
   Repeat with the competing comparison, the earlier tests alone and
   the completed file. Keep the checks for ordinary Python lessons.
