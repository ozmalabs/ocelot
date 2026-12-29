# Learning an initial statement from different bodies

29 December 2026. Begin at `3de22976`. Studio `ad76155c` gives a
pointer handler an early return. [SYDIT](https://www.microsoft.com/en-us/research/publication/systematic-editing-generating-program-transformations-from-an-example/)
derives edits for new locations from a demonstration and its context.
[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-from-examples/)
generalises expressions across examples. Here the practical question
is whether an event name in a newly inserted statement can come
from the **new** handler, even if every handler body is different.

The initial test showed two short JavaScript callbacks with parameters
`event` and `pt`. The inserted statement compared the corresponding
pointer ID to the active ID and returned on mismatch. In separate
trials the two names were the same. Neither `arrow_function` nor
`assignment_expression`, with or without terminals, transferred the
guard to Studio. The terminal layouts were inconsistent. The other
views either could not bind the inserted value or matched nothing.

## Plan before changing the graph

```mermaid
flowchart LR
    A[Show two different insertions] --> B[Locate the preserved remainder]
    B --> C[Check complete groups on each side]
    C --> D[Learn parameter bindings on the shorter region]
    D --> E[Replay every full demonstration]
    E --> F[Check the same structure on a new record]
    F --> G[Ask the instructor which sites are intended]
    G --> H[Check existing content and exclusions]
    H --> I[Render and verify the selected region]
```

* Use the existing binding and replay operations. A new statement
  must be complete and its insertion preserve all of the original
  body. Never take an unbound value from a teacher's example. Check
  duplicate insertion, changed evidence, conflicting or missing groups
  and several sites on one line.
* A common parameter layout alone says little about where to insert
  a statement. Let a caller name the intended sites by line and byte,
  independently of where the teaching examples came from. Preserve
  this instruction on restart. It cannot override an exception, a
  conflict or a mismatch.
* Test non-code records first. Then exercise different languages,
  check behaviour with independent inputs on controlled fixtures and
  reproduce the Studio guard using separately authored demonstrations.
  Compare the actual scoped edit to the recorded source. Record any
  remaining production work and distinguish hand guidance from
  automatic predictions. Do not run the sibling projects.

## Results with the same engine

The graph at `cb724083` can learn the insertion from a shorter
region shared by the examples. It checks group boundaries, learns
which fields to copy from the new input, preserves the rest and
replays the entire observed result each time. It asks where to use
the lesson. An explicit answer cannot force a match. An existing
group with the same layout can also block a valid second insertion.

* In a delivery exercise, boxes held different numbers of items.
  From red and blue examples the graph inserted a grey label into
  the selected grey box after restart. Different containers, missing
  groups and protection prevented an edit.
* In a Python example the graph put a guard using `n` before two
  statements it had never seen. The two functions in the controlled
  fixture behaved as expected on all 41 integers from −20 through 20.
  In JavaScript a different parameter, a similar existing check and
  a missing parameter gave one edit among three selected callbacks.
  See the [code tests](../tests/test_code_practice_migrated.py) and
  [group tests](../tests/test_binding_transfer_migrated.py).

## Guided Studio replay

I inspected `ad76155c` and wrote 16 examples for eight separate
lessons. The paired texts totalled 1,045 bytes. The instructor also
specified the grammar views, order and ten working positions.
Without a position the first guard lesson listed nine candidates
and changed nothing. The [replay](../evaluation/repository_coding/guided_studio.py)
uses a new CLI process for every teaching and recall request. Git
applies each reviewed preview in a disposable directory. No step
duplicated an edit on immediate repetition.

The [final file](../evaluation/reports/ocelot_native_20261229/guided-studio.json)
matched `graph/studio/studio.mjs` byte for byte. The guard learned
from `event` and `pt` used `e` in the cancellation and release handlers.
Studio's own test file was withheld during generation and supplied
separately for grading. This is an inspected implementation, with
more instruction than the size of the change warrants. It provides
no evidence that Ocelot could derive the requirements from the ticket
or write the test file itself.

### Independent checks on a trusted archive

After the source comparison I added a separate, optional test stage.
It exports a disposable archive, builds TypeScript, then runs the
recorded tests. The agent never runs the sibling code. The old file
failed on a second pointer's movement. The generated file passed the
desktop and mobile workflows, separate display, 256-worker fixture
and subscription checks in both headless Firefox and Firefox with
software WebGL. Node reported 141 passed, five skipped and no failures.

Removing individual changes in separate copies exposed two gaps.

* Without handling lost capture, headless Firefox still passed.
  The WebGL workflow tests landmark movement. The same omission
  left coordinates displaced and failed at line 192.
* Without the initial press guard, the original headless workflow
  also passed. A separate check dispatches another pointer press
  during an active drag and observes attempts to take capture. It
  failed without the guard and passed with the generated file.

Two simplifications of redundant conditions could each be omitted
without failing the headless workflow. Passing a behaviour check
alone would not explain every byte in the patch.

Use the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises).
The default command compares text only. To repeat the independent
tests on a trusted copy add `--check`. Supply `tsc` and `xvfb-run` on
`PATH`, Playwright in `NODE_PATH`, its Firefox installation and software
WebGL. The recorded run used TypeScript 5.9.3, Node 26.13.1 and
Playwright 1.65.1.

```bash
out=$(mktemp -d)
python -m evaluation.repository_coding.guided_studio ../ozmastudio "$out/replay.json"
```
