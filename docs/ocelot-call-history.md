# Can one lesson change real calls?

30 December 2026. Freeze the first lesson and the selection before
testing. Use [the same five tips](../evaluation/repository_coding/mixed_history.py)
as the preceding instruction studies. Nothing in the examples is
drawn from those commits.

## Plan

```mermaid
flowchart LR
 A[Find calls changed in an actual commit] --> B[Save a parent file and two names]
 A --> C[Set aside the changed line and whole file]
 D[Teach a call on a short made-up file] --> E[Review a new example and reload]
 B --> F[Request a different change]
 E --> F
 F --> G[Record the response before opening either reference]
 C --> H[Grade the isolated change and whole file separately]
 G --> H
 H --> I[Repeat with an explicit address and on completed inputs]
```

* Use the first 2,000 first-parent commits at each tip. Retain
  bounded, readable changed sources in the existing inventory.
  Compare corresponding lines in equally sized replacement hunks.
  Require a call with unchanged arguments and exactly one edit
  to the expression naming the function. Accept identifiers and
  names joined with dots or double colons, including nested calls.
* Pick one example per revision. Suppress duplicate input or
  answer text across the five projects. Report revisions previously
  named in the tracked studies and unlisted revisions separately.
  Unlisted is an exposure check, not proof of independence.
* Ask for `route OLD through NEW` with actual names supplied.
  Compare with a second request on the original parent including
  the exact line and byte column. Keep the same demonstrations.
  The location is extra help. Neither request supplies the desired
  source line. Count any patch on the completed isolated version
  as a repeated edit.
* A correct isolated edit is the parent's bytes with just that
  substitution. A complete file must match the entire historical
  result byte for byte. Neither score establishes that a call
  change is desirable or correct in isolation. Never run code
  from a historical file.

## First result

The [selection](../evaluation/reports/ocelot_native_20261229/calls-selection.json)
contains five revisions from Ozagia, 16 from Ozma, seven from the
SDK, one from OzmaOS and three from Studio. Ten were unlisted.
A fresh session for each language saw the small call example from
[the question study](ocelot-confirm-an-instruction.md), confirmed
the displayed second edit and restarted before each request.

[First responses](../evaluation/reports/ocelot_native_20261229/calls-responses.json)
were saved before scoring. The first scoring attempt compared a
file digest with one computed from compact JSON. It stopped before
grading. The corrected check verifies the saved bytes. The
[first scores](../evaluation/reports/ocelot_native_20261229/calls-first.json)
use those original responses.

| Assistance | Exact on 22 earlier | Exact on 10 unlisted | Other edits | Complete files |
| --- | ---: | ---: | ---: | ---: |
| Two names | 1 | 0 | 0 | 0 |
| Two names and an address | 3 | 0 | 0 | 0 |

All 32 controls withheld. The matches were in Ozma `21b83239`,
Ozagia `48c74712` and Studio `4f2785ce`.
The names alone identified the first one.

## Development plan

In 17 cases the old syntax differed from the observed groups on
the call. The demonstrations named ordinary functions and many of
the requests named members or qualified paths. Six sites were
nested inside other calls. In four more cases an outer call started
at the same byte as another candidate. A precise location cannot
identify a field that is opaque in the observed record.

1. Supply one additional example using a member in a different
   context. Keep the graph and parser fixed. Measure the cost and
   the change in coverage.
2. Expose nested calls without losing the enclosing source. Test
   ambiguity, overlaps, shadowing and qualified names. Require
   the resulting grammar to agree with observed examples.
3. Keep this selection closed. Use a separate sample to check
   any further claim about transfer.

### Vary the instruction

In the [first replay](../evaluation/reports/ocelot_native_20261229/calls-varied.json)
we added a third full example to each lesson. `route desk.select
through table.fetch` changes a call with a receiver. The statement
also has a different parent. No recognition rule changed.

| Assistance | Exact on 22 earlier | Exact on 10 unlisted | Other edits | Complete files |
| --- | ---: | ---: | ---: | ---: |
| Three examples and names | 7 | 3 | 0 | 0 |
| Add an address | 15 | 4 | 0 | 0 |

Three of 32 controls produced an extra preview. Each started
with two calls using the old name. After the grader supplied the
isolated edit, one source and one destination remained. Two had
identical arguments. In the other case the source and destination
were in different functions. This is a real cost of wider coverage.
The results on these revisions are now development results.

### Check for a possible prior result

In the [repeat check](../evaluation/reports/ocelot_native_20261229/calls-repeat.json)
the graph asks for an explicit position when the proposed record
already exists. It can also recognise the learned output with the
requested destination in a different file or enclosing record. An
unnamed source is still eligible in the same scope with a different
payload. The CLI shows the possible existing result and the remaining
candidate separately. This check covers fixed records. The separate
rule for a varying list checks keys in the insertion.

The same ten changes matched without an address and the same 19 with
one. None of the 32 repeated requests produced another patch. All
three conflicts above now require a position.

### Nested calls and addresses

The [first nested replay](../evaluation/reports/ocelot_native_20261229/calls-nested.json)
exposed inner records. It reproduced 16 changes from the names and 23
with an address. A chain such as `read(x).render()` has two calls
starting at the exact same byte. The explicit position originally
failed because the reader required one call at that byte.

The [address replay](../evaluation/reports/ocelot_native_20261229/calls-locations.json)
supplies all readings starting at an explicitly requested byte.
The graph checks the learned input and declines overlapping predictions.
Two disjoint inner calls can be changed in one preview. The reader
splices byte ranges and reparses the complete file. It requires the
expected fields and ranges, intact children and unchanged enclosing
grammar. The observation limit is 8,192 records or two MiB of
overlapping ranges per file. Other lessons still use a partition
of the source. The original examples here use outermost occurrences.

| With the third demonstration | Earlier | Unlisted | Total exact | Withheld | Other edits | Complete files |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Names only | 9 | 7 | 16 | 16 | 0 | 0 |
| Also supply an address | 20 | 9 | 29 | 3 | 0 | 0 |

There were no patches on the 32 controls in either replay. The three
withheld requests with locations would change references to local
names in Python. The other languages lack equivalent compiler scope
checks. A matching fragment can still depend on other changes from
the same commit. No project was executed here.

## Reproduce

From the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises)
with the five repositories in the parent directory, run the following.
Use the implementation at each measurement to reproduce earlier
answers. The selection phase reads history and the grader reads
the held references. The request phase reads the parent and two
names for each task.

```bash
folder="$(mktemp -d)/calls"
python -m evaluation.repository_coding.call_history "$folder" --prepare ..
python -m evaluation.repository_coding.call_history "$folder" --run simple
python -m evaluation.repository_coding.call_history "$folder" --grade simple
python -m evaluation.repository_coding.call_history "$folder" --varied --run varied
python -m evaluation.repository_coding.call_history "$folder" --varied --grade varied
```
