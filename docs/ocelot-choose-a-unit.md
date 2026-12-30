# Finding the unit of an edit

30 December 2026. Start at `d8101c05`.

An instructor can already show a [change to a label](ocelot-names-in-text.md).
The instructor also has to name the right syntax field. In that
replay a particular field worked for only four of 79 files. Can
the graph use the edit itself to choose a useful boundary?

[Refazer](https://arxiv.org/abs/1608.09000) learns tree transformations
and ranks possible generalisations. [Blue-Pencil](https://www.cs.utexas.edu/~amiltner/bluepencil.pdf)
separates identifying examples from learning how to edit.
[Next Edit Prediction](https://arxiv.org/abs/2508.10074) treats the
location and the content of an edit as parts of the prediction.
Here we can check each separately. First ask which kind of record
might explain the change. Then measure which locations a question
covers and what the answer actually teaches.

## Plan

```mermaid
flowchart LR
 A[One edited file] --> B[Expose tokens and named ranges]
 B --> C[Find boundaries that explain the whole difference]
 C --> D[Compare other occurrences in the original]
 D --> E[Choose a unit or report competing boundaries]
 E --> F[Learn through ordinary practice]
 F --> G[Check the question and reload]
 G --> H[Compare with explicit units and unchanged controls]
```

1. Keep line mode and explicit units unchanged. Try `--unit auto`
   with one working example. Supply plain ranges and typed values
   from the parser. Decide on the graph which positions correspond,
   where the change starts and whether a peer shares the pattern.
   Use the same decision on non-code records.
2. Retain the context that distinguishes similar operations. Test
   insertions, disjoint edits, aliases for the same boundaries,
   competing ranges, missing peers, stale input, UTF-8 positions,
   nested expressions and refusal without the graph rule. Require
   an explicit answer before anything can be previewed.
3. Show the chosen unit and compare automatic selection with that
   explicit input. Count refusals. Replay every method input, then
   separate any new examples from those already inspected. Record
   proposals before reading expected files. Give no credit for
   reviewed sites or edits following a wrong approval.

## Automatic selection

With `--learn-edits --unit auto`, supply one edited file and a
parent. The adapter reports grammar leaves, intervening bytes and
the outermost spans for each named node and field. The
[graph rule](../scripts/gen_binding_transfer_seed.py) finds
occurrences that explain the entire change. It requires all other
occurrences of that kind to stay aligned. It compares field kinds
and retained evidence in the original. An occurrence can vary in
attributes, but must still contain the cues removed by the edit.

The graph prefers an exact or one-field match, then the wider
context, fewer differences, more comparable occurrences and fewer
unrelated ones. A tie over different ranges asks for `--unit`.
When two names cover exactly the same ranges in both files, the
graph takes the first name in sorted order and lists both. Future
recall uses that name. The two names may have different scope in
another file.

Only one occurrence may have changed within a candidate view.
The original needs 2 to 128 fields and its replacement at most
128. There must be another comparable occurrence, with at most
8,192 other occurrences in total. This choice by itself never
licenses an edit. Review the chosen unit, positions and options.
As with explicit units, inspect the preview before using it.

## On the method inputs

The [automatic replay](../evaluation/reports/ocelot_native_20261229/methods-auto.json)
at `83ece218` selected a unit in two of 79 files. In Ozma it found
the value of the declaration on its own. One review produced the
[one further correct label](../evaluation/reports/ocelot_native_20261229/methods-auto-grade.json).
In the other file, a control, it asked no question. The remaining
77 files had no matching unit under these constraints. Choosing
the unit automatically saved one piece of instruction on a known
case. It did not solve any new method examples.

## Separate comparison on first edits

For the next comparison use [the first Git hunk](../evaluation/repository_coding/first_hunk.py),
without selecting for any syntax unit. Start from the same five
tips and the [method inventory](ocelot-learning-in-place.md#first-comparison-on-different-revisions),
excluding revision IDs already referenced at `83ece218`.
Use zero context and the Myers diff without indent adjustment.
Keep files with one to 64 replacement hunks, all with both removed
and added lines. Require the parent, working copy and final file
to parse. Verify the changes reconstruct the final source. Give
Ocelot only the parent, a working copy containing the first hunk
and the path. Use a fresh world per file.

Freeze the selection before generating any outputs. Require the
same response when the selected unit is later supplied explicitly.
Save every alternative independently, including refusal, before
grading. Score whole-file agreement. Where the chosen unit still
accounts for every held edit, also count approvals, subsequent
predictions and wrong predictions separately. A control has no
remaining edit. Even an unanswered question on one represents
work for the developer.

At `7db97c80` the [selection](../evaluation/reports/ocelot_native_20261229/hunks-selection.json)
had 41 files. We committed the
[automatic responses](../evaluation/reports/ocelot_native_20261229/hunks-auto-first.json)
before [grading](../evaluation/reports/ocelot_native_20261229/hunks-auto-first-grade.json).

| Changes still needed | Files | A unit was selected | Questions | Complete files with further work |
| --- | ---: | ---: | ---: | ---: |
| None | 22 | 1 | 1 | n/a |
| One hunk | 6 | 1 | 1 | 0 |
| More than one hunk | 13 | 2 | 0 | 0 |

The 19 files with work left had 101 further hunks. **None of the
19 files was completed.** There were no unreviewed predictions.
The reviewer would have needed to decline a request to drop a
second attribute in the control. In Ozma `71e7fce4`, approving the
second method gave the same twelve grammar leaves as the target
body when we ignored gaps after grading. It did not reproduce the
line breaks or add the accompanying tests. This was one suggested
answer and earned no independent credit.

Reading the differences afterwards revealed that a first hunk
can be documentation, part of an API change, or one of several
unrelated tasks. Further changes often involve different shapes.
An ability to choose a syntax unit has limited value without
evidence about **which changes belong together**. The same paths
and close revisions can appear in other studies. The sample
excludes known revision IDs and does not measure general
repository repair.

## Repeat

Use the [study environment](ocelot-native-learning.md#environment-for-the-history-exercises)
and [method inputs](ocelot-learning-in-place.md#repeat).
The following steps process local Git objects and review diffs
only. Use fresh directories and output names.

```bash
python -m evaluation.repository_coding.first_hunk "$study/hunks"
for set in methods hunks
do
    python -m evaluation.repository_coding.field_views "$study/$set" --auto \
        --submit "$study/$set-auto.json"
    python -m evaluation.repository_coding.field_views "$study/$set" \
        --submit "$study/$set-auto.json" --grade "$study/$set-auto-grade.json"
done
```

## Choosing a unit from two or more examples

30 December 2026. Start at `77ba1516`. The [live update](ocelot-surrounding-edits.md#studio-result)
needed the teacher to name `expression_statement/*`. In the same
two-file demonstration, `--unit auto` gave `need_unit`. With `--within`,
both automatic selection and omitting the unit raised an error.
Can the graph decide which surrounding record to use from the
demonstrations alone?

### Plan for paired examples

```mermaid
flowchart LR
 A[Read both versions of each file] --> B[Find views covering all changes]
 B --> C[Observe the changed occurrences and their groups]
 C --> D[Check complete children in both versions]
 D --> E[Choose a common view or ask the teacher]
 E --> F[Use the existing learner and restart]
 F --> G[Compare matches and patches at the original locations]
```

* Limit automatic selection for `--within` to a new lesson with
  at least two working replacements. Require unchanged text
  between corresponding occurrences, including file boundaries.
  Use the graph’s existing test for a complete change inside a
  larger group. Prefer the narrowest cover that accounts for
  the individual demonstrations. Ask about incompatible ties.
  Keep the ordinary selector and explicit choices available.
* Test records without code, multiple files, differing lengths,
  missing evidence, the order of presentation, ambiguous boundaries
  and removal of either decision rule. Hold the target out until
  after teaching. Use the same cases with the chosen and supplied
  grammar names and save every refusal.
* Compare the [Studio updates](ocelot-surrounding-edits.md#studio-result),
  [Ozagia observer](ocelot-surrounding-edits.md#guided-result),
  [OzmaOS writer](ocelot-contained-edits.md#guided-ozmaos-replay)
  and [SDK setup and assertion](ocelot-in-context.md#sdk-results).
  Use the exact intermediate files of the earlier exercises.
  Report the original address confirmations separately. Compare
  teaching a whole unit and isolating its changed part, since
  the latter can also change what is learned.

### Before changing the selector

The [comparison](../evaluation/repository_coding/paired_units.py)
saves a fresh lesson in each condition. It loads a fresh copy for
the first request and again for confirmation. The five inputs
are the same intermediate versions used by the earlier guided
exercises. It checks the earlier SDK patches and the byte digest
of the OzmaOS input before giving credit. All five changes and
the addresses have already been seen.

In the [first run](../evaluation/reports/ocelot_native_20261229/paired-units-first.json),
omitting the unit raised a validation error on all five inputs.
Naming the unit produced the expected five patches when we
retained the earlier teaching choices. Switching to `--within`
while *teaching* cost one patch even with the correct name.
For SDK setup, isolating the edit removed a line that showed
which object receives the new setting. The pattern reported
`unbound_output` and made no suggestion. Choosing a name and
keeping enough of a demonstration are separate problems.

### Pairing the observations

The graph [compares ranges](../scripts/practice_units.py) by
checking each gap between successive occurrences in order. That
includes the ends of the files and the document names in
a multi-file example. If a view explains every difference
with two to 64 replacements, it requests the full group structure
of just those replacements. It checks the returned names and
indices and requires a complete change inside the same kind of
group in every pair. It prefers more separate examples, then
fewer fields across both sides of the replacements. Conflicting
intervals or group boundaries at the same rank require a choice.
The original and changed documents are removed from the view
and the temporary observations are cleared after comparison.

In the [first selection run](../evaluation/reports/ocelot_native_20261229/paired-units-by-name.json),
three of five automatic lessons offered the original sites and
produced the same patches after confirmation. The graph chose
`await_expression/*` on Studio and `block/*` in all four Python
tasks. For those four, `function_definition.body/*` covered the
very same examples. Breaking the tie alphabetically worked for
Ozagia and OzmaOS. It missed both SDK changes. In a class, the
outermost block contains the methods. It is not the body of a
method. The check lesson learned successfully but offered no
locations. The setup lesson still had an unbound output.

### Keeping the demonstrated role

When the intervals and group structures agree, prefer the
observed role in the parent. For example, a function body
remains a function body inside a class. A block can also
belong to the class or to an unrelated conditional. The
[tests](../tests/test_practice_units_migrated.py) show the
difference and require a question for incompatible ties even
when one candidate has a named role.

With this [tie break](../evaluation/reports/ocelot_native_20261229/paired-units-by-role.json),
four of five automatic lessons matched the original offers
and patches. The assertion lesson found the body in the class.
SDK setup still failed. The first unchanged statement showed
only a pair of limits. The second named the object the inserted
statement had to address. Both the explicit and inferred units
kept only the first statement when taught with `--within`.
