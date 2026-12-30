# Carry an edit through a repeated operation

30 December 2026. Begin with `3e671d81`. In the
[recorded calls](ocelot-select-structure.md) two edits in Ozagia
changed a path calculation. Neither a supplied view of a call
nor the automatic view recovered either remaining change.
The [earlier work on groups](ocelot-contained-edits.md) also
withheld both. The original two examples always used the
same quoted directory. That is weak evidence for what to do
with a variable.

[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-examples/)
learns transformations from changed programs. The [Stratego traversal
combinators](https://spoofax.dev/background/stratego/strategy-combinators/traversal/)
separate which subterms to visit from the rewrite itself.
[Code transformation rule synthesis](https://arxiv.org/abs/2609.03592)
evaluates how far examples carry across changes. Here we can hold
an already learned rule fixed and ask how much of the difficulty
lies in finding a place to apply it.

## Plan

```mermaid
flowchart LR
 A[Compare known examples and an extra lesson] --> B[Freeze offered sites and resulting patch]
 B --> C[Check tests on the original and partial changes]
 C --> D[Measure the link around a complete group]
 D --> E[Recognise more copies of that operation]
 E --> F[Rebuild the enclosing groups]
 F --> G[Require one site per record and explicit confirmation]
 G --> H[Reparse and compare every group]
 H --> I[Check transfer on a different operation]
 I --> J[Repeat the project checks and other guided changes]
```

* The teacher shows two short changes to expressions in a
  different file. Vary the first component. Retain the operation
  that joins it to the rest. Use `--learn-edits --within` without
  a grammar name. Reload on the same working file as before,
  where two changes to binary paths have already been made.
  Record the first response, then approve **every offered
  address**. No expected locations go into the request. Retry
  on the result. This is a guided exercise on a known file.
* Compare full files with Ozagia `8267c65b`. Run its five module
  tests on the parent, working file, partial changes and full
  result. Separately create a nested package with direct and
  directory targets. Check every discovered target. The tests
  run against an isolated copy. Do not build a package.
* Require evidence for the side, grouping and linking token in
  each teaching pair. Check each enclosing level in the graph.
  Keep ordinary lessons and the prohibition on crossing an
  unrelated boundary. Test both directions, a different operator,
  an incomplete group, duplicate matches, local names, exceptions,
  a record outside programming, restart and a second application.
* Revisit the isolated CLI and previous guided exercises. Count
  changes to prior proposals, extra questions and supplied work.
  A successful extra lesson leaves the original result from two
  examples alone unchanged as evidence.
