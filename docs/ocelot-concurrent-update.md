# Test a concurrent update from both sides

30 December 2026. In a new run of the [Studio exercise](ocelot-surrounding-edits.md#studio-result)
on `ad76155c`, **the complete writer preview still failed** at
`graph/tests/browser.mjs:533`. The trend was empty after the second
revision. The trace confirmed the 220 ms pause was on
`second.json.part`. The display and both screen sizes had passed.
Earlier runs demonstrated that writing an empty live file could
lose the selection. The new failure shows that moving the pause
to the temporary file alone is insufficient.

## Isolate the order of events

The reader in `graph/multi-live.mjs` checks the path, opens the
file and checks the result. It checks again after reading and
before publishing. A change detected at the later checks gets
one fresh poll. A change between the first check and opening the
file instead cleared the display immediately. Both routes still
validate the file before displaying it.

The [test hook](../evaluation/repository_coding/studio_poll.mjs)
delays the fixture’s actual rename to a specified point in the
next poll. It uses real filesystem results. We first ran the
256-worker section of the original browser test three times at
each point, keeping the temporary-file writer fixed.

| Publish the second file | Original reader | Proposed reader |
| --- | ---: | ---: |
| Before the metadata check | 3/3 | 3/3 |
| Between that check and opening the file | 0/3 | 3/3 |
| Immediately after opening the file | 3/3 | 3/3 |

The [replay](../evaluation/reports/ocelot_native_20261229/studio-polling.json)
repeats each combination once. It checks for the original
empty trend at line 533 in the failing case. It also runs the
project’s test for losing a source and recovering it. The original
failure did not record the order of these calls. This experiment
establishes a way to cause the failure. It leaves the precise
cause of that particular run open.

## What the teacher supplied

The teacher identified the reader, chose to distinguish a file
change from other errors, and wrote two examples totalling 762
bytes across both versions. They use the same final comparisons
and error messages as the intended change. The other conditions
and error constructor differ. The [lesson and grading code](../evaluation/repository_coding/studio_polling.py)
record exactly what the graph saw.

An initial lesson in ordinary function bodies learned a subtree
but offered no locations in the nested reader. Examples in `try`
blocks produced the right behaviour with an indentation difference.
Matching the project's two-space indentation recovered the exact
intended text. No syntax name was supplied. After a restart
Ocelot inferred the edit in `try_statement.body/*` and offered just
the block at `29:9`. Approving it split line 34 into two checks.
It retained the original condition on file type, size and age,
and used the existing change response only for a difference in
file identity. A second request gave no more locations.

With that reader, delaying an empty write to the live file still
failed on both the original and partial writer. The combined
preview passed the full browser workflow with and without the delay.
The checks ran on disposable copies. Studio itself is unchanged.

The result shows transfer of an existing
[rule for moving intact subtrees](ocelot-surrounding-edits.md).
The investigation, distinction between error cases, choice of
demonstrations and timing experiment came from the instructor.
Ocelot did not diagnose concurrency or deduce a retry policy.
