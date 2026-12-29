# Which edits fix a failing check?

30 December 2026, Melbourne. Start at `d5e5010e`.

The [function experiment](ocelot-edit-examples.md#results)
did not cover any changed function in the sample. An existing
suite can exercise a larger piece of software. Can a test
identify where to use a lesson in a different language?

## Plan

```mermaid
flowchart TD
 A[Give the agent one lesson and one source file] --> B[Find supported changes]
 C[Check the original with a trusted observer] --> D{Any failures}
 D -->|No| E[Leave the source alone]
 D -->|Yes| F[Ask for every eligible single change]
 B --> F
 F --> G[Measure the requested versions independently]
 G --> H{How many versions pass every check}
 H -->|One| I[Verify the selected bytes against the observations]
 H -->|Several| J[Show ambiguity without selecting a winner]
 H -->|None| K{Have pairs been tried}
 K -->|No| L[Ask for all pairs within budget]
 L --> G
 K -->|Yes| M[No demonstrated repair]
 I --> N[Preview and run independent checks]
```

Use the smallest successful set. Never combine individual successes
without testing the combination. Check each version against the
original, including all previously passing controls. Reject missing
or different suites, mismatched names or files, stale evidence and
partial batches. Set a bound before trying any edits. The graph
chooses all versions to measure and interprets the results. An
observer can run tests only when supplied by the caller. Normal
previews continue to run no repository code.

## First case

The [Studio exercise](../evaluation/repository_coding/guided_studio.py)
used eight lessons and ten supplied positions to reproduce
`graph/studio/studio.mjs` from OzmaStudio `ad76155c`. Keep seven
lessons and their eight positions, including the guard on pointer
down. Apply those first. Reuse the last lesson, two examples of
adding a guard to a callback, with **no positions for it**.

An unaddressed query returned nine sites and no patch. Asking
for each separately revealed that four lacked the assignment
context shared by both examples. Five could actually be changed.
Two insertions are needed. On this partial implementation, test
the effect of releasing or cancelling a drag with the wrong
pointer. Protect the original pointer and check both successful
and stray events. Keep the original browser suite out of selection.

Check the resulting file byte for byte and run Studio's browser
and unit tests separately. Record the number of test runs, any
human information and the behaviour of the smaller alternatives.
Compare against choosing all offered sites. This is a guided
replay of a known solution. None of the remaining seven operations
count as independent successes.
