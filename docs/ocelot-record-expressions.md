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
