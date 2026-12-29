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

## First patches

Both ticket-only requests needed clarification. The
[first patch digests and results](../evaluation/reports/ocelot_behaviour_20261228/guided-initial.json)
were committed at `1ecd5a95` before reading the implementations. We had
seen the parents and new tests and developed operations for these tasks.
This evaluates whether Ocelot can make a specified change. The
[separate library trial](ocelot-library-transfer.md) measures first attempts
on unfamiliar tasks.

| Scope | Starting point | First proposal | After reading the implementation |
| --- | --- | --- | --- |
| Ozagia scheduler | 41 of 65 passing | 65 twice and after restart, plus 14 independent checks | The first policy meets 2 of 10 additional published-policy checks. More precise instructions meet all 10 |
| Ozma tile regions | 10 passing, new tests cannot compile against the old API | All 11 published checks and four independent checks | The first policy differs on all three comparisons of exact regions. The pixel policy matches on 32,778 paired updates |

### Choosing one job per project

The title asked to rank dependency-ready work and check independent
publication decisions. We scoped the change to two selectors in
`project_runner.py`. The isolated tests reported 24 failed imports.
There was no execution frame for either missing function. The graph
links each failure to its own import and call example. It recovers the
shared arguments, shape of an example row, the existing six-slot
limit and 40-digit revision format. A reviewer chooses how to rank.

The [first answer](../evaluation/reports/ocelot_behaviour_20261228/schedule.json)
uses 154 bytes of guidance. It ranks by priority, project, work and
intent. It ignores malformed rows, accepts repeated identities and
returns a tuple of shallow copies. We checked all 64 forward-edge
subsets on four projects against all 16 subsets of verified projects,
a chain of 1,500 projects, priority before truncation and other choices.
The public tests caught eight of 13 deliberate faults. The additional
checks caught the other five. Replay withheld all 13 partial changes.

The published implementation delegates ranking to a helper in
`project_backlog.py` added in the same commit. We included that file
only for comparison. It orders by date within priority, then project,
intent and work. It rejects unpinned projects, invalid identities, unknown
priorities and duplicates. It returns a list of original dictionaries.
It passes nine of the 14 initial probes. The remaining five depend on
the chosen contract. Both implementations pass the 65 upstream tests.

After inspection, a [249-byte direction](../evaluation/reports/ocelot_behaviour_20261228/schedule-instructions.json)
produced the same outcomes as the published implementation on both
sets of probes, with all 65 original checks passing. Removing dates,
changing the last two keys, skipping malformed rows or copying the
results each broke an additional check while preserving all 65.
The editor still changes one file. It does not implement the public
backlog helper or the wider publication work.

We also ran the [earlier two changes](ocelot-repository-methods.md)
and the scheduler from `25ac8293`. Only generated edits advanced the
source between requests. Each saved question was answered after a
restart and each result was rechecked from its saved session. The
successive checks improved from 33 to 38, 38 to 41 and 41 to 65.
All three instructions still replayed as satisfied. All 29 additional
tests across the three policies passed together. Nothing claimed,
dispatched or approved live work.

### Which pixels changed

The [first renderer instruction](../evaluation/reports/ocelot_behaviour_20261228/regions.json)
specifies changed **tiles**. Ocelot reused the clipped loop, retained
the first full frame and combined touching runs into at most 16
rectangles. A fragmented frame falls back to the original bounding box.
An error retains the previous successful regions. The public tests
caught four of seven omissions. Additional checks caught all seven,
including dropping vertical merging and overflowing one position early.
One of these tests exercises all 4,096 patterns on a four-by-three grid.

The published implementation narrows each tile to its changed pixels
and clears the list on error. It passes two of our original four extra
checks. We added an explicit policy for each difference. The
[pixel comparison](../evaluation/reports/ocelot_behaviour_20261228/pixels.json)
used both versions in a single disposable Rust test binary. Each update
checked the ordered rectangles, aggregate damage, tile count, seed
bytes, returned errors and every retained pixel. All 32,778 comparisons
matched. The first instruction failed all three comparison tests.
The additional checks detected all ten omissions, including six the
published tests missed. Structural replay declined each altered edit.

The generated code keeps the existing tile traversal, updates the
region list in fixed storage and inspects differing pixel slices before
they are copied. The published code uses scratch space and a different
traversal. We measured behavior on the specified inputs. Rendering
throughput, whole-appliance integration and display behavior remain
unmeasured.

## Reproduce the guided comparisons

Build the editor and set up the test environment as in
[the coding guide](ocelot-coding-ability.md). Use local histories with the
specified objects. Each command needs a new output path. These are
isolated previews and test runs.

```bash
python -m evaluation.repository_coding.behaviour.schedule --siblings .. --output /tmp/ocelot-schedule.json
python -m evaluation.repository_coding.behaviour.regions --siblings .. --output /tmp/ocelot-regions.json
python -m evaluation.repository_coding.behaviour.pixels --siblings .. --output /tmp/ocelot-pixels.json
```

[Try the ranking and region instructions](ocelot-coding-ability.md#rank-work-after-checking-dependencies).
The [scheduler tests](../tests/test_repository_schedule.py) use print
stations. The [renderer tests](../tests/test_repository_regions.py) use a
separate byte buffer. Both check policy changes independently.
