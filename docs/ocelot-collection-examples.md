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
