# Guided changes in a scheduler and a renderer

29 December 2026

Can a maintainer explain a policy, point to trusted checks, and leave
Ocelot to derive the changes from the surrounding code? Test two parts
of larger commits. Keep the [unseen repair comparison](ocelot-cross-package-repair.md)
separate. These are development tasks.

## What to measure

[SWE-Gate](https://arxiv.org/abs/2609.04167) evaluates the requirements
from review separately from whether a fix passes functional tests.
[TEBench](https://arxiv.org/abs/2605.06125) distinguishes broken tests,
stale checks and missing coverage. Use the published tests first. Then
write independent checks of the policy and see which mistakes each
suite would miss. Include replay on a partial edit. [Research on asking
for a distinguishing example](https://www.microsoft.com/en-us/research/publication/user-interaction-models-disambiguation-programming-example/)
motivates asking about the choice that remains unresolved.

## Scope fixed before reading the new implementations

* In Ozagia, start at `8947400bbab864d2093c8860a2a92645d8262083`.
  Use the next commit `b05aea0b6a85400ff82058cecf01533f294f9d7a`
  for the subject and `tests/test_project_runner.py`. Target only the
  ProjectRunner part of the request to rank work. Check what happens
  at equal priority and which dependencies rule out a choice. Leave
  unrelated backlog and publication changes out of the score.
* In Ozma, start at `50f348a26ae605ca162b1dbe0598ed3c05ae80b9`.
  Use the tests and public interface of the tile changes in
  `72851ff0beda7fd6bc20ecc1022adbd3aa0658f9`. Target only
  `ozma-appliance-native/vendor/ozma-video/src/tiles.rs`. Check that
  changed areas stay covered, that unchanged regions stay separate
  when possible and that exceeding capacity has a defined fallback.
  This requires no display hardware. Do not count the rest of the
  appliance or the GPU work.

The file paths, sizes and names of added functions and types are known.
Keep the production changes out of view until the first generated
patches have been measured. Study the parent implementations and the
new tests as needed. Record extra instructions, affected files and
coverage gaps. Use temporary copies for every edit and check. Do not
run a live worker, modify an appliance or change a sibling checkout.

## Work order

```mermaid
flowchart TD
  A[Pin parents and the scope of each change] --> B[Run the current editor and inspect the failures]
  B --> C[Recover the eligible inputs and ordering policy]
  B --> D[Trace the tile loop and its consumers]
  C --> E[Test scheduling on two different schemas]
  D --> F[Test coverage and capacity on independent grids]
  E --> G[Keep the first answers and comparison records]
  F --> G
  G --> H[Open the published implementations and compare]
  H --> I[Probe omissions and modified inputs]
  I --> J[Verify the editor and the wider installation]
```
