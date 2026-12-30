# Which other uses can supply a missing word?

31 December 2026. The [field experiment](ocelot-field-transfer.md)
left a question about instruction. When teaching a change to a read,
does an instructor want words from assignments and method calls too?
Sometimes the only correct spelling is in an initializer. Sometimes
it is the name of a completely different operation.

[Learning Syntactic Program Transformations from Examples](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-examples/)
treats finding where an edit applies as part of learning the change.
The [PROSE interaction model](https://www.microsoft.com/en-us/research/project/prose-framework/interactivity/)
lets an instructor refine the constraints and inspect where outputs
came from. Here we can reuse a constraint that Ocelot has already
learned about a site. The instructor should decide whether that same
constraint also applies to sources of missing words.

## Experiment

Keep the existing word list by default. Allow the instructor to ask
for words witnessed inside the learned context. Show how much this
excluded. Record the choice with the evidence. Never infer a reason
to narrow the search from the fact that one answer would pass.

```mermaid
flowchart LR
 A[Demonstrations] --> B[Learn shared syntax roles]
 C[Source bytes] --> D[Read roles on each occurrence]
 B --> E[Compare roles at all matching sites]
 D --> E
 E --> F{Instructor requested the same context}
 F -->|Yes| G[Require a matching use of every word]
 F -->|No| H[Keep the original vocabulary]
 G --> I[Check the whole cost before ordering tests]
 H --> I
 I --> J[Verify edits and compare outcomes in both orders]
 J --> K[Report one answer or explain the uncertainty]
```

1. Use Python's own syntax for field access and whether a field
   supplies the function in a call. Teach reads, writes and calls
   separately and together. Distinguish passing a field as a
   function argument from calling the field itself.
2. Count each spelling once. Preserve every observation of the
   spelling when checking identical results elsewhere. Only count
   eligible input sites towards the cost. Trace evidence must reach
   an eligible occurrence. Never expand the budget to complete a
   search. Try a change of evidence mid-comparison.
3. Run the [same exercises](ocelot-field-transfer.md#repeat-a-run)
   with mixed quotes and a limit of 256, first without and then
   with the extra instruction. Keep the 18 mistakes, 13 controls,
   checks, grading and original files fixed. Record lost repairs,
   wrong patches, refusals and total work. These are exposed tasks.
4. In a separate example give the only right spelling outside the
   demonstrated role. Keep that loss visible. Test whether two
   answers can both pass weak checks after narrowing and what a
   stronger check changes.

## Results

With the extra instruction off, the [scoped reports](../evaluation/reports/ocelot_native_20261229/field-transfer/scoped)
repeated byte for byte at `d7f6da1d`. The new option admitted more
requests. That cost **216 extra suite runs** with two gaps and
initially recovered no more files.

| Condition | Exact files out of 18 | Other detected mistakes | Runs with two gaps | Runs with wrong field supplied |
| --- | ---: | --- | ---: | ---: |
| All words | 6 | 3 too large, 1 ambiguous | 602 | 240 |
| [Same context](../evaluation/reports/ocelot_native_20261229/field-transfer/context) | 6 | 2 incomplete, 2 ambiguous | 818 | 308 |
| [Same context and corrected attribute bindings](../evaluation/reports/ocelot_native_20261229/field-transfer/attributes) | 8 | 2 ambiguous | 964 | 380 |

Supplying the incorrect field gave the same exact files in each
row. The table excludes clean controls. All thirteen produced no
patch. Two were over the limit without the added constraint.
With the constraint, all thirteen passed unchanged in 26 suite
runs. Eight of the 18 deliberately changed files also passed
unchanged. Every proposed repair matched the original bytes.
These totals include the eight undetected mistakes.

In the SDK, a name such as `db` could also be a local. In
`pack.db` the member name has no such binding. The graph now uses
the observed attribute group when comparing visible names. It
still checks `pack`. That fixed both incomplete trials. The
Studio tests accepted both `active` and `finished` in place of
`samples`. The Ozagia tests accepted both `omitted_runs` and
`reason` in place of `truncated`. Ocelot withheld both.

## When to ask for the same context

Add `--same-context` to a [tested request with gaps](ocelot-locating-words.md).
This applies the roles shared by the demonstrations to the words
available to fill a gap. In the Python API pass `same_context=True`
to `complete_working_edit`. Inspect `completion.pool` for counts
before and after filtering.

For example, when reading a value, excluding assignments and calls
cut the [small exercise](../tests/test_practice_completion_migrated.py)
from 14 runs to six and gave the same edit. But if `item["price"] = 0`
is the only mention of `price`, the option withholds the right word.
It returns `no_word` without running the suite. The default can
use this spelling. Filtering also cannot resolve two surviving
reads that both pass. An additional check can.

[Repeat all five comparisons](ocelot-field-transfer.md#repeat-a-run)
or [try withholding the object too](ocelot-locating-the-object.md).
