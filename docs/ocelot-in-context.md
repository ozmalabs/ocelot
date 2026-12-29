# Completing a missing expression inside a learned edit

30 December 2026, Melbourne. Start at `b863e0ce`.

Ocelot [learned a collection expression](ocelot-collection-examples.md)
and passed the SDK test when a person supplied the surrounding
code and a helper. How much of that Python change can the graph
make when starting at parent `fbb6cf4b`?

[Smyth](https://arxiv.org/abs/1911.00583) uses examples from
assertions to fill holes in partial programs.
[Lee, Lee and Yi](https://popl26.sigplan.org/details/POPL-2026-popl-research-papers/54/Inductive-Program-Synthesis-by-Meta-Analysis-Guided-Hole-Filling)
study how the order of filling holes affects pruning.
Here the teacher can show where a loop and assertion belong
without also writing the expression that computes the answer.
A marked call inside that sketch can give the input expressions
in order. Use constraints from the actual source before treating
a fragment as a valid place to fill. The teacher supplies the
labels directly. There is one hole.

## First attempt

After seeing the change, a developer wrote pairs of demonstrations
for the setup, a nested test with a missing calculation, and a
third item in two tuples. Each pair varies names. The teacher
demonstrates the organisation of the test, method calls and new
layout names. Show the graph a position only in response to a
question about a matching body. Count all three previews separately
and check the whole file.

Two previews worked. Ocelot refused to insert the loop, saying
only that a name was reserved. Giving the teaching functions the
same local names for `limits`, `batch` and `ends` still failed.
The class defines a method called `check`. Reading `self.check`
does not read a local named `check`. A smaller example showed
the converse problem. Ocelot proposed changing `send(mode=z)`
to `send(mode, z)` in a function with a local `mode` even though
the demonstration read a global. It counted the keyword as
an existing use. Both mistakes concern binding, independently
of whether the program runs.

## Plan

```mermaid
flowchart TD
  A[Replay three taught edits on the original file] --> B[Compare binding roles in the graph]
  B --> C[Name the conflicts that require different examples]
  B --> D[Check placement and reparse the entire change]
  E[Give whole results on unrelated inputs] --> F[Ask for missing boundary evidence]
  F --> G[Induce an expression and check the readback]
  D --> H[Observe an addressed call with its local arguments]
  H --> I[Check names and bind the inferred program at this site]
  G --> I
  I --> J[Reparse the edited file and verify the argument mapping]
  J --> K[Test the module and controls on an isolated snapshot]
```

* Use existing syntax groups to distinguish attribute names and
  keyword labels from local reads. Respect true collisions, even
  when the same spelling is used both ways. Keep explicit review
  for a match within a larger body.
* Require a deliberate marker and location. Verify local operands,
  variable capture, stale source, order and multiplicity of reads,
  preservation of unrelated text and an independent program
  readback. No need to execute the target file for a preview.
* Compare the completed SDK module with the historical change.
  Try both boundary answers. Remove individual edits and check
  what an ordinary passing test run can and cannot detect. This
  is a guided exercise on an inspected example. The separate
  prose change in the SDK is outside this exercise.
