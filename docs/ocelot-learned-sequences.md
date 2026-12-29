# Teaching one instruction for several edits

30 December 2026. Starting point `bcdd5228`.

A partner pays the basic fee. A reviewer has taught two kinds
of change, replacing a price and redirecting a call. Today they
must supply both instructions in full and decide [whether to
check them together](ocelot-joint-edits.md). Can they teach
`raise rush from 3 to 6 keeping basic` and then give just one
instruction with new names and amounts?

## Why test it

[DreamCoder](https://arxiv.org/abs/2006.08381) learns abstractions
from solutions and can reuse earlier ones in new combinations.
[Hierarchical Skill Evolution](https://arxiv.org/abs/2610.35616)
looks for recurring evidence across coding tasks.
[Break It Down, Pass It On](https://arxiv.org/abs/2608.20274)
reports that reusing a whole task can hurt performance, while
smaller skills transfer better in their studies. The last two
papers study language model agents. Here the graph learns the
relation between two descriptions from approved experience.
The component lessons and the new test suite each still have
work to do. We need controls for stale, incomplete and misleading
examples before treating a shorter instruction as progress.

## Plan

```mermaid
flowchart TD
 A[Teach individual edits] --> B[Check whole changes on different files]
 B --> C[Give each successful preview an instruction]
 C --> D[Find common lessons, order and word correspondences]
 D --> E[Replay all demonstrations and save the graph]
 E --> F[Ask once on another file after restart]
 F --> G[Check every new edit and the final file]
 C --> H[Change a lesson or report a failed check]
 H --> I[Require the old routine to stop]
 G --> J[Compare with spelling out every step and run unseen checks]
 I --> J
```

1. Require a teacher to name a checked preview. Learn from at least
   two different source files by content. Use the order that
   succeeded, including any postponement. Keep simultaneous checks
   distinct from ordered checks. Exclude previews produced by the
   learned instruction itself from training.
2. Reuse graph operations for learning from typed fields. Keep
   word order, repeated arguments and fixed terms. Every varying
   word must have a use and every varying argument needs a source.
   The same fixed phrase can identify a fixed sequence. Reject
   conflicting meanings and unsupported changes in layout.
3. Let the graph select a single supported meaning, recover the
   step instructions and request measurements on fresh code.
   Recheck the evidence at confirmation. A previous pass cannot
   substitute for a run on the current source.
4. Compare the short instruction and the explicit steps on the
   price exercise with fresh values and layouts, then try a second
   language. Include a missing requirement, a counterexample to a
   saved preview and missing rules. Count training cost and
   additional checks. Keep results on previously seen tasks
   separate from independent coding ability.
