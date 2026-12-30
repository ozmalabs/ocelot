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

## Results after restart

The [experiment](../evaluation/repository_coding/transfer/typed_history.py)
shows the two functions used as lessons. They supplied the entire
normalization algorithm. The graph had to identify the common unit,
carry the new inputs through it, decide which variants to try and
compare the observations. Neither the SDK function nor a position
in it was given as instruction. Each row began with a fresh load.

| Source and tests | Suite results in order | Decision |
| --- | --- | --- |
| Parent with no test files supplied | No runs | Ask about line 87, column 13 |
| Parent with its own tests | 87 pass | Leave alone |
| Parent with the new regression test | 87 pass, 1 fail → 88 pass | Edit line 87 |
| Same, add a similar function below | 87/1 → 88/0 → 87/1 | Edit line 87 |
| Same, add that function above | 87/1 → 87/1 → 88/0 | Edit line 92 |
| Completed file with the new test | 88 pass | Leave alone |

All ten tested versions compiled. The three selected patches
applied independently in empty directories. Each gave the
historical implementation bytes with the extra function, if
present, unchanged. The [record](../evaluation/reports/ocelot_native_20261229/typescript-sdk.json)
includes a fingerprint of every version and its test identities.
We first read the implementation blob from the new revision in the
scoring step of this replay. The instructor had already seen it.
The new test is supplied, so this reproduces one implementation
file of a two-file change.

To reproduce, use a trusted local SDK clone. The commands install
its locked dependencies outside the checkout. The experiment runs
the SDK compiler and test code, so use a disposable environment.

```sh
out=$(mktemp -d)
git -C ../ozma-sdk archive 2b97c357 typescript | tar -xf - -C "$out"
(cd "$out/typescript" && npm ci --ignore-scripts --no-audit --no-fund)
OZMA_NO_LLM=1 python -m evaluation.repository_coding.transfer.typed_history \
  ../ozma-sdk "$out/typescript/node_modules" "$out/result.json"
```

## Test a preview at the command line

The [CLI exercise](../tests/test_practice_node_migrated.py)
teaches the same examples from a Git diff, saves the graph and
requests an edit to a file with two candidates. Switching just the
expectations in the three trusted tests selects line 3 and then
line 7. The source stays untouched.

Use `--test-edits constraints.mjs` with an edit preview. Repeat
the flag for extra test files. Supply test files with distinct
basenames and import the selected sources relative to the root.
The [reader](../domains/node_checks.py) uses Node installed under
`/usr` and Bubblewrap on Linux. It mounts the supplied files read-only
without network access or project dependencies. Choose trusted,
self-contained tests that take less than 15 seconds per run.
[Node's type stripping](https://nodejs.org/api/typescript.html#type-stripping)
does no type checking and excludes TSX. Use the separate project
build above for the compiler check. Coverage-based word inference
and lesson comparison still require Python.

Use a runner with JUnit file names and final counts. Checks with
repeated names in the same file use occurrence order. Keep those
tests in a stable order. Skips, pending cases, file-level fallback
results, incomplete counts and nested checks without individual
outcomes invalidate the run. An observed pass is evidence only
for the behavior the tests cover.

## Teaching from an export

At `f638b7a2` the three new examples in
[the grammar tests](../tests/test_practice_typescript_migrated.py)
gave `different_scope`. They name functions inside exports. The
reader now also supplies the field of a file-level item and the
digests of the bytes on either side of that field. The
[graph](../scripts/practice_units.py) accepts a unique declaration
in the `declaration` field only if the outer kind, field and both
digests agree. It still accepts two direct definitions.

The three examples now transfer to a function in a new file,
in either order relative to a similar function. They keep a
different call inside the other function intact, including in TSX.
Six other examples still withhold the lesson for a change of export,
an added comment in the wrapper, a repeated name or a nested
definition. All 51 grammar, history and seed checks passed.

On Studio `40e6a032` the graph selected `parseAuthoredWorld`
at line 108, column 8 in `graph/src/workspace.ts`. The instruction
`guard comparison` returned `unsupported_instruction`.
Finding the declaration does not imply the graph can use the edit.
