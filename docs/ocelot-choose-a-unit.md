# Finding the unit of an edit

30 December 2026. Start at `d8101c05`.

An instructor can already show a [change to a label](ocelot-names-in-text.md).
The instructor also has to name the right syntax field. In that
replay a particular field worked for only four of 79 files. Can
the graph use the edit itself to choose a useful boundary?

[Refazer](https://arxiv.org/abs/1608.09000) learns tree transformations
and ranks possible generalisations. [Blue-Pencil](https://www.cs.utexas.edu/~amiltner/bluepencil.pdf)
separates identifying examples from learning how to edit.
[Next Edit Prediction](https://arxiv.org/abs/2508.10074) treats the
location and the content of an edit as parts of the prediction.
Here we can check each separately. First ask which kind of record
might explain the change. Then measure which locations a question
covers and what the answer actually teaches.

## Plan

```mermaid
flowchart LR
 A[One edited file] --> B[Expose tokens and named ranges]
 B --> C[Find boundaries that explain the whole difference]
 C --> D[Compare other occurrences in the original]
 D --> E[Choose a unit or report competing boundaries]
 E --> F[Learn through ordinary practice]
 F --> G[Check the question and reload]
 G --> H[Compare with explicit units and unchanged controls]
```

1. Keep line mode and explicit units unchanged. Try `--unit auto`
   with one working example. Supply plain ranges and typed values
   from the parser. Decide on the graph which positions correspond,
   where the change starts and whether a peer shares the pattern.
   Use the same decision on non-code records.
2. Retain the context that distinguishes similar operations. Test
   insertions, disjoint edits, aliases for the same boundaries,
   competing ranges, missing peers, stale input, UTF-8 positions,
   nested expressions and refusal without the graph rule. Require
   an explicit answer before anything can be previewed.
3. Show the chosen unit and compare automatic selection with that
   explicit input. Count refusals. Replay every method input, then
   separate any new examples from those already inspected. Record
   proposals before reading expected files. Give no credit for
   reviewed sites or edits following a wrong approval.
