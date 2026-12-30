# Teach a change in a particular method

31 December 2026. Start at `1e367572`. The instructor can already
[teach the role of a name](ocelot-naming-a-coding-scope.md) inside
a top-level function. In a class, two independent implementations of
the same operation can legitimately use the same name. An instruction
such as `in Preview.render change fetch into load` should tell the graph
which declaration the instructor means even when both classes refer
to `fetch`. Moving the class should preserve the meaning.

## Motivation

[CODESTRUCT](https://arxiv.org/abs/2604.05407) describes addressing
named syntax trees and checking that edits parse.
[SHERLOC](https://arxiv.org/abs/2606.24820) distinguishes finding a
file from supplying a diagnosis a repair can use.
[Agentless](https://arxiv.org/abs/2407.01489) separates location,
repair and validation. Those studies concern model-based agents.
Here the question is how far Ocelot can go using the existing graph
operations and two local examples. Measure what the instructor
supplies at each stage. A matching location alone earns no credit.

## Plan

```mermaid
flowchart TD
 A[Freeze real method changes and two examples per role] --> B[Measure the existing graph]
 B --> C[Read declarations and their enclosing syntax]
 C --> D[Match both parts of the requested name in each revision]
 D --> E[Learn which word refers to the pair of declarations]
 E --> F[Find a fresh site after restart]
 F --> G[Swap the classes and reverse the teaching]
 F --> H[Refuse repeated identities and unrelated inner scopes]
 G --> I[Replay history and grade the isolated change and the complete file]
 H --> I
 I --> J[Check a historical change with tests, including another implementation]
```

## Method

Start with the same five project pins, path and source limits, and
[split by grammatical role](ocelot-finding-a-role.md#historical-comparison).
Use direct named methods in bodies of top-level Python or JavaScript
classes. Keep test sources in this sibling replay. Use direct definitions
to keep the first exercise small. Exclude a repeated class within a file
or a repeated method in one class. A class and method may have the same
name. Qualify the method with the class name everywhere. Select changes
of exactly one named field inside a method. Ignore blank, long or
multiword fields as in the earlier study.

Teach using the first two distinct examples per role from raw Git
snapshots and let the graph infer the field. Test all remaining
eligible changes in each group, including the cases for which it
cannot use a teacher. Give both spellings in every instruction.
Separate the result with a line and column from the location-free
attempt. Retain string replacement as a comparator. Repeat on
finished files to detect edits that should have stopped. Keep the
first answers, repeat in reversed teaching order, and identify any
subsequent change as development. This replay reuses familiar
histories and supplies the right address by name. It tests
instruction following. It says little about bug finding.
