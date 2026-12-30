# Teaching directly from a commit

31 December 2026. The [two-function exercise](ocelot-learning-from-whole-functions.md)
uses a script to cut functions out of the history. A developer already
knows the file, a name and what the edit means. Can those three
observations and a commit ID replace the extraction script?

## Baseline at `ec5eb986`

A teacher supplied both full versions of the file, the phrase,
`function_definition/*`, `--within` and the line at which the chosen
function starts. The worker change had three functions on each side.
The graph asked for a second instruction after seeing line 17. At
`f69c6db6` the teacher identified `investigate` at line 83. The file
went from seven outer functions to nine. The adapter stopped with
`preserve the number of syntax units` before the graph could use the
example.

## Plan

```mermaid
flowchart TD
 A[Read both blobs at a single parent commit and its child] --> B[Observe names and ranges in both complete trees]
 B --> C[Graph checks identity, scope, kind and change]
 C --> D[Refuse missing, unchanged or ambiguous examples]
 C --> E[Read the selected ranges in their original context]
 E --> F[Use ordinary instruction learning and save the evidence]
 F --> G[Restart between examples and before a fresh request]
 G --> H[Compare with the earlier explicit and tested previews]
 G --> I[Repeat with a different language and change]
```

The teacher names one declaration. Neither the line nor the grammar
name should be necessary. Do not infer a rename, accept ambiguous
spellings, teach unrelated changes, run project code or change the
checkout. Preserve the strict checks on ordinary working edits.
Measure the result at the same new printing request. Keep the target
worker's second change out of the lesson.
