# Can Ocelot continue a change within a mixed revision?

29 December 2026. Start at `c93f33fb`. The earlier
[syntax comparison](ocelot-syntax-units.md) found only six unfinished
recorded call migrations in 2,093 files. Any change outside calls
disqualified a whole file. In the last 2,000 first-parent commits at
the [five pinned tips](ocelot-native-learning.md) the same history
filters give 5,260 candidate paths before checking syntax.

## Plan before selecting the cases

```mermaid
flowchart LR
    A[Align a single kind of record] --> B[Freeze a split by revision]
    B --> C[Teach the first two replacements]
    C --> D[Compare a line view and a syntax view]
    D --> E[Inspect development errors]
    E --> F[Test the change outside programming]
    F --> G[Freeze the new graph]
    G --> H[Compare both versions on the reserved set]
```

* Use the same Git inventory and exclusions as the recorded syntax
  comparison. Try outer calls and literal records. In Python use
  `call/argument_list` and `dictionary/pair`, in JavaScript
  `call_expression/arguments` and `object/pair`, and in Rust
  `call_expression/arguments` and `struct_expression/field_initializer_list`.
* Require the same number of outer occurrences and the same immediate
  parent kinds in both versions. Pair them in source order. Take two
  to 64 replacements. Keep only cases with another change **outside**
  the selected units. An ordinal match may include a move or a different
  use. This is a positional editing exercise.
* Use the parent with just the first two replacements as the input.
  The expected output is the parent with all replacements of this kind.
  Both must parse. Exclude repeated pairs of parent and expected file,
  and keep at most one path and view per revision. Use the original
  digest order for files and digest order for views. Cap each project
  at 40 with further replacements and 40 controls.
* Keep previously referenced revisions in development. Otherwise reserve
  commits whose digest begins with `0` through `5`. This reserves
  about three eighths without a target count per group. Related files
  and topics may recur. No claim of unseen projects or authors.
* Keep both sets private. Before reviewing any development errors,
  save the line and syntax responses using the [existing harness](../evaluation/repository_coding/syntax_units.py).
  Apply patches with Git. An exact subset is partial. Any unwanted
  change is wrong. A control needs no further edit. No sibling source
  runs. Publish counts and digests. Keep the review set closed until
  after freezing the new rules. A complete case still leaves the
  unrelated work in the revision undone.

## Development

The [first submissions](../evaluation/reports/ocelot_native_20261229/scoped-first.json)
at `81f27ea6` yielded the following results. The 90 development
revisions include 46 previously referenced ones. Thirty more revisions
remain reserved.

| View | Complete | Wrong | Withheld | Correct remaining sites | Controls changed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lines | 0 | 1 | 29 | 0/87 | 1/60 |
| Syntax | 2 | 0 | 28 | 5/87 | 0/60 |

The first two replacements in one Ozagia file involved different
functions. Five later calls resembled the second demonstration. Another
file showed the same change twice, then a similar record with a different
middle value. The original pair could not tell us whether that middle
value mattered.

Test a new question. When a lesson cannot continue, look for records
matching the original values at the demonstrated changes. Ask the
teacher about one such record. Offer no edit on the strength of that
similarity alone. Accept the instructor's explicit selection of sites
in the working file, recording all other working edits outside the
new practice. Preserve the original lesson.

For one prompted exercise, show the selected site's actual outcome
from the scoped revision. For an unchanged site give an instruction
to preserve it. For a changed site teach a new practice including
the suggested demonstration and the answered site. Compare to showing
the first available site in source order with the same suggested
demonstration. Count the cost and check only the remaining work. If
a demonstration finishes the exercise count it separately. Use the
same procedure in the reserved set.

### Results and a finer observation

At `9931a408` the graph requested five demonstrations in development.
[One answer](../evaluation/reports/ocelot_native_20261229/scoped-answer.json)
completed two Ozagia changes, one with four sites still to edit and
one with a single remaining site. A third response finished an OzmaOS
exercise by itself. Both controls stayed put. The first-site comparison
made no further changes. The direct answers before instruction retained
both successes, the same five correct edits and no errors. These
examples informed the design.

Two other files motivate a separate observation. One record includes
several nested calls inside a single value. A different change adds
a nested field in records at different indentation depths. Try exposing
terminal grammar tokens and their gaps for the same named record.
Represent indentation in separators relative to the opening line
when possible. Preserve the original spelling of all tokens, including
strings and comments.

Compare the two views separately on the same files. The instructor
chooses how far to open a record. Do not take the better score per file.
Check that a change observed once in one example and several times in a
second can generalise to all non-overlapping matches in a new observation.
Block overlap, a previously written target and unexplained differences.
Compare the finer view before and after trying to learn multiplicity.
Keep the direct and single-answer comparisons on the original view.

## Where does a repeated replacement end?

Two [development attempts](../evaluation/reports/ocelot_native_20261229/scoped-repetition-trials.json)
point in opposite directions.

* With the smallest changed span, a demonstrated replacement of
  `legacy(a)` with `fresh(a)` in a nested expression also changes
  `legacy(b)`, which the test wanted left alone. This policy completed
  an Ozma dictionary with three replacements left inside a single unit.
* Keeping every shared neighbour protects `legacy(b)`. In the Ozma case,
  the examples all followed the same conditional keyword. This policy
  changed two of the three calls but missed the one under a conjunction.
  A partly edited unit is a wrong result.

Give the graph the observed group boundaries. Look for the smallest
complete group enclosing each occurrence that was shared across input
and output, inside the observed constant surroundings. Hold onto the
other neighbours when such a boundary is missing. Verify this separately
with grouped signals, without a parser or any code vocabulary.

## Which part of the record fixes an insertion point?

The OzmaOS example that prompted relative indentation still failed at
`56c38e6e`. Two equal-length demonstrations both added the same group.
The next record had a different layout *after* the insertion point.
An aligned map consequently declined it.

Check for a complete new group directly before another of its kind
that survives intact. Require the same leading fields, old neighbour
and separator in every demonstration. The records may differ later.
Before adding anything, learn the shortest initial sequence that
distinguishes the new group from all such groups in the inputs.
Test an existing entry with the same beginning but a different value,
changed neighbours, another container and another record type. Test
the same idea on grouped loads without source text.

## Frozen comparison

The graph at `4363bf00` and the earlier one at `81f27ea6` ran with
the same engine. Both read the inputs selected before development.
The [results](../evaluation/reports/ocelot_native_20261229/scoped-frozen.json)
include the digests of the selections, submissions and grades. No
earlier reference to a reserved revision was found in the prior reports.

| Set and view | Complete | Wrong | Withheld | Correct remaining sites | Controls changed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development, original syntax at `4363bf00` | 2 | 0 | 28 | 5/87 | 0/60 |
| Development, [terminals before learning groups](../evaluation/reports/ocelot_native_20261229/scoped-terminal-first.json) | 1 | 0 | 29 | 3/87 | 1/60 |
| Development, [terminals with shared surroundings](../evaluation/reports/ocelot_native_20261229/scoped-terminal-boundaries.json) | 1 | 0 | 29 | 3/87 | 0/60 |
| Development, terminals with groups | 3 | 0 | 27 | 5/87 | 0/60 |
| Reserved, line view at either revision | 0 | 0 | 7 | 0/18 | 0/23 |
| Reserved, original syntax at either revision | 0 | 0 | 7 | 0/18 | 0/23 |
| Reserved, terminals with groups | 0 | 0 | 7 | 0/18 | 0/23 |

**No reserved edit was completed independently.** On the original
view the graph asked for one demonstration on each of two revisions.
[One answer](../evaluation/reports/ocelot_native_20261229/scoped-review-answer.json)
finished the remaining change itself. The other preserved a control.
Choosing the first site yielded no changes either. The development
answer results matched the earlier five responses byte for byte.

The token view adds a different ability. It changed three calls in
one dictionary in Ozma and added a field to a longer OzmaOS structure.
These were both examples used in development. Today's count treats
each outer structure as a single site. The initial control error
carried a local name into a different function. The graph now asks
when a shared container is missing. Container names are observations,
not a check of name resolution. A new demonstration in a different
function can remove that constraint.

### Reproduce

Run from Ocelot with the [checkout environment](ocelot-native-learning.md)
and the five Git histories. Use fresh private directories. `select`
is implicit in the first command. The selected folders contain source
text including the held changes. Only share the summary.

```bash
study="$(mktemp -d)/scoped"
python -m evaluation.repository_coding.scoped_units "$study" --siblings ..
for part in development review; do
    cp -r "$study/$part" "$study/$part-tokens"
    python -m evaluation.repository_coding.syntax_units submit "$study/$part"
    python -m evaluation.repository_coding.syntax_units submit "$study/$part-tokens" --terminals
    python -m evaluation.repository_coding.syntax_units grade "$study/$part"
    python -m evaluation.repository_coding.syntax_units grade "$study/$part-tokens"
    python -m evaluation.repository_coding.scoped_units --answer "$study/$part" "$study/$part-answer.json"
done
```

To reproduce the earlier syntax response, run just the ordinary submit
and grade commands from `81f27ea6` on another clean copy of the same
selection. The `--answer` exercise uses the original syntax view.

## How much does identifying related examples help?

Now that all 120 revisions have been scored, count both parts as
development for this comparison. Use the 37 files that originally had
more than two replacements. In one condition teach all of the first
three edits. In another mark just the second and third as related with
`--teach-site`. Keep the first edit present in the file. Use both
views and all eligible files, without choosing the better result by
file. The choice of the latest pair was motivated by an Ozma example
with several similar structures after a different first edit. No new
agent rule is needed for this test.

Count a three-replacement file as a control. A replacement made by the
teacher earns no credit. On the others, count exact remaining edits and
complete files on the same terms as above. Never run the sibling code.

### Results of grouping the last two examples

At `4363bf00`, only 16 of the 37 still needed an edit. In the
[comparison](../evaluation/reports/ocelot_native_20261229/scoped-third.json)
all four conditions left the 21 new controls alone. No method made
an incorrect change on the other 16. The last two examples helped
in an Ozagia call migration and an Ozma struct change.

| View and demonstrations | Complete | Partial | Withheld | Correct sites |
| --- | ---: | ---: | ---: | ---: |
| Syntax, all three | 3 | 1 | 12 | 5/68 |
| Syntax, last two | 4 | 2 | 10 | 11/68 |
| Terminals, all three | 2 | 1 | 13 | 4/68 |
| Terminals, last two | 3 | 2 | 11 | 9/68 |

Recreate both selections above and run
`python -m evaluation.repository_coding.scoped_units --third "$study" "$study/third.json"`.
The last-two condition supplies an extra instruction.
