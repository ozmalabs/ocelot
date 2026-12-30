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

### Preserve the source of a copied value

30 December. Start at `7805856c`. Try this before taking
a demonstration apart.

1. Compare aligned records while all examples are still complete.
   Locate varying fields in the changed outputs. Look for typed
   inputs that supplied the same value in every demonstration.
2. Move the proposed boundaries just far enough to keep those
   input positions, including competing sources. Never bisect a
   group. If the demonstrations do not align, leave the original
   frame calculation alone.
3. Check both ends, simultaneous dependencies, unrelated neighbours,
   disagreements, one example, examples in reverse order, amended
   evidence and missing rules. Try non-code records and a Python
   function after restart. Require all five comparisons to record
   any change in offered sites, even if the intended file agrees.

### Results with the extra context

The [binding rule](../scripts/gen_binding_transfer_seed.py)
uses variation across the full examples to find potential sources
for each varying output in the change. It compares the kind and
the value at each position in every pair. The outermost matching
positions limit how far the graph can discard neighbours. The
graph then uses the original boundary check. A matching field
inside a statement keeps the whole statement. It considers all
matching sources. Two sources which always agreed during teaching
must keep agreeing for the lesson to work.

The extra comparison applies to two to 64 fresh records with
matching layouts, groups and initial boundaries. Each side can
have up to 512 fields. Other cases use the earlier isolation
rule. Present the examples together. The agent cannot recover
an omitted neighbour from a lesson it has already reduced.
The [record and source tests](../tests/test_practice_context_migrated.py)
exercise one or both ends of a replacement. They also check a
disagreement on recall and a change to the teaching evidence.

In the [final comparison](../evaluation/reports/ocelot_native_20261229/paired-units.json),
all five automatic lessons offered the same locations and
returned the same patch and final bytes as the earlier guided
choices. All five withheld the edit until confirmation.

| Lesson | Selected unit | Sites offered | Confirmations |
| --- | --- | ---: | ---: |
| Studio writes | `await_expression/*` | 6 | 3 |
| Ozagia planner | `function_definition.body/*` | 1 | 1 |
| OzmaOS writer | `function_definition.body/*` | 1 | 1 |
| SDK setup | `function_definition.body/*` | 1 | 1 |
| SDK assertion | `function_definition.body/*` | 1 | 1 |

These are five individual steps in four known projects.
Each lesson still needs two examples. This removed the need
to know the grammar name for these steps. The teacher still
chose the intended behaviour and seven sites. The comparison
does not run the project tests or measure independent repairs.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.paired_units "$out/paired-units.json"
cmp "$out/paired-units.json" evaluation/reports/ocelot_native_20261229/paired-units.json
```

### Teach two edits without a syntax name

From the Ocelot root, try this in Bash. Keep the saved agent
outside the temporary project. Only load your own trusted sessions.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/project"
git init -q "$repo"
cat > "$repo/demo.py" <<'BEFORE'
def a(p):
    begin()
    run(p)
def b(q):
    begin()
    run(q)
BEFORE
git -C "$repo" add demo.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm before
cat > "$repo/demo.py" <<'AFTER'
def a(p):
    send(p)
    begin()
    run(p)
def b(q):
    send(q)
    begin()
    run(q)
AFTER

ocelot=(python -m scripts.ocelot_code --root "$repo")
"${ocelot[@]}" --file demo.py --learn-edits --within \
  --save-session "$work/state" --json > "$work/lesson.json"
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/lesson.json")

cat > "$repo/use.py" <<'TARGET'
class Work:
    def do(self, item):
        prepare()
        begin()
        run(item)
TARGET
again=("${ocelot[@]}" --load-session "$work/state" --recall-edits "$lesson" --within --file use.py)
"${again[@]}" || test "$?" -eq 2
"${again[@]}" --target-site 3:9
```

The demonstration adds `send` before `begin`. The argument is in
the following call to `run`. Inspect `$work/lesson.json` to see
the selected unit and `taught_parts`. The first recall identifies
lines 4–5, inside the method body that starts at line 3, byte
column 9. Only the second recall previews `send(item)`. Both leave
`use.py` untouched. With an ambiguous unit the graph asks for a
grammar name. At the time of this trial, one example in this
mode still needed an explicit unit.

## An example without a grammar name

Start at `655b8a25`. On the [older directory inputs](ocelot-directory-history.md#first-results-on-the-older-commits),
automatic selection returned `need_unit` for 39 of 56 pairs.
Sometimes the examples are doing different jobs. In Ozagia
`80e31fc8` both add a local import. Only the second shows how to
normalize a response before stripping whitespace. After inspection
we tried teaching just `paper_review.py`. With `--within` it needed a
grammar name. With `function_definition.body/*` and one confirmation
after a restart the preview matched the whole of `review.py`.

[EditLord](https://www.cs.columbia.edu/~junfeng/papers/edit/)
makes the steps learned from pairs explicit. The
[transformation rule study](https://arxiv.org/abs/2609.03592)
distinguishes the ability to apply a rule from getting the right
answer. [BigBag](https://arxiv.org/abs/2606.24446) measures reuse on
other clients, including cases where clients call the same API
differently. Here the teacher can show an edit in an actual file.
Can the graph find a useful question about a second file without
the teacher specifying a grammar?

1. With `--within` in one file, prefer all existing multi-example
   interpretations. If none covers the changes, inspect the single
   replacements. Require one complete child in the original record
   and unchanged surroundings. Reject conflicting boundaries.
2. Keep the one-example review rule. No change without a confirmation.
   Check the exact proposal, a different source, an ambiguous site,
   an unrelated file and a binding conflict. Test a restart and
   remove the decision rule as a control.
3. Repeat the inspected Ozagia case. Then measure each demonstration
   separately in all 56 older groups. Supply the name of the first
   remaining small edit in path order. Independently try the first
   unchanged file in path order where one exists. Reload for each file.
   Answer `use` only for a single trial question with that option.
   Keep the results before and after this simulated answer separate.
   Compare with the original automatic choice, the two-example
   `within` result for that file and a literal replacement learned
   from one demonstration. Keep header-marked groups separate.
4. Count opportunities, exact files, wrong changes and changes to
   unchanged controls. These are inspected inputs. The supplied
   filename and the answer are both help. A question on a control
   is a cost even when its patch would be rejected. Keep this
   exercise separate from the frozen directory comparison.

### How a single change earns a question

At `6045c55d` the [graph](../scripts/practice_units.py) prefers
separate examples. Only when it cannot find a multiple-example
reading of the changed spans in one file does it inspect individual
ones. The previous test for a single edit expected `need_unit`
at this point. It now checks both the request for the groups and
the continuing refusal in a multi-file comparison.

The old part must consist of one complete child. The graph checks
the unchanged surroundings, the new boundaries and the groups.
Two interpretations can agree on the change but include different
other sites. It can prefer a reading whose before and after spans
are a subset of every other equally good reading, with identical
demonstrated spans and groups. Incomparable scopes still require
guidance. This decision applies only to choosing where to look.

With the Ozagia demonstration the graph initially found a tie.
Both readings identified the same function. One saw 21 blocks,
the other only the 20 function bodies among those blocks. The
narrower reading transferred to a saved session and offered exactly
one question on the named target. Choosing `use` recovered the entire
file, including the blank line after the new import. The location
was not supplied.

### Try an edit from one example

The teacher wants to decode HTML entities in two small readers.
The first function shows what that means. Only the second has a
guard before the assignment. Start at the Ocelot root with the
[practice environment](ocelot-native-learning.md#environment-for-the-history-exercises).

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
cat > "$repo/title.py" <<'PY'
def title(text):
    label = text.strip()
    return label
PY
cat > "$repo/subtitle.py" <<'PY'
def subtitle(text):
    if text is None:
        return ""
    label = text.strip()
    return label
PY
git -C "$repo" add title.py subtitle.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm original
cat > "$repo/title.py" <<'PY'
def title(text):
    from html import unescape

    label = unescape(text).strip()
    return label
PY
ocelot=(python -m scripts.ocelot_code --root "$repo" --json --explain)
"${ocelot[@]}" --file title.py --learn-edits --within \
  --save-session "$work/lesson" > "$work/demo.json" || test "$?" -eq 2
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/demo.json")
"${ocelot[@]}" --file subtitle.py --load-session "$work/lesson" --within \
  --recall-edits "$lesson" --save-session "$work/review" > "$work/ask.json" || test "$?" -eq 2
python -c 'import json,sys; print(json.load(sys.stdin)["questions"][0]["options"])' < "$work/ask.json"
```

Check the two alternatives. `use` adds the import and changes the
assignment. `keep` leaves the reader alone. If you want the first
option, use the request ID from the saved question. This command
prints a patch and leaves both files untouched.

```bash
request=$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' < "$work/ask.json")
"${ocelot[@]}" --file subtitle.py --load-session "$work/review" \
  --answer-edit "$request" use > "$work/result.json"
python -c 'import json,sys; print(json.load(sys.stdin)["patch"], end="")' < "$work/result.json"
```

In a disposable copy the original reader kept the literal `&amp;`.
The preview passed `git apply --check`. After applying it there,
`subtitle(" &amp; ")` returned `"&"`, `subtitle(" other ")` returned
`"other"` and `subtitle(None)` still returned `""`.

### What one demonstration changed

We compared `655b8a25` with `6045c55d` on the older groups.
Each of the two demonstrations was used alone on the **same** named
target and control. There are 98 unmarked trials on 49 target files.
The [initial learner](../evaluation/reports/ocelot_native_20261229/one-first.json)
found no full edits. The [one-example question](../evaluation/reports/ocelot_native_20261229/one-child.json)
gave the following results. No tests were run on these predictions.

| Method | Complete targets | Other changes on targets | Changes on unchanged controls |
| --- | ---: | ---: | ---: |
| Literal replacement from one file | 2 | 3 | 1 |
| Earlier two-file `within` result, counted twice | 2 | 0 | 0 |
| One file, no answer | 0 | 0 | 0 |
| One file, answer a sole trial if offered | 5 | 4 | 0 |

The graph asked 12 questions about targets and eight about controls.
Only nine on targets met the answer condition. None on controls did.
The five complete results concerned five different targets. Of the
other four, three reproduced a part of the change. Two of those are
[the OzmaOS examples](ocelot-corresponding-rows.md). An SDK preview
added an option but still lacked an import change and two changes
in the validation logic. In the fourth case, the first demonstration
left a long value on one line. The second demonstration for the
same target showed the required break and matched the file exactly.
These results depend on what the teacher showed and which file
was named. They give no credit for finding the target.

Requiring an untouched sibling before learning a whole-document
edit at `52bd6c63` kept all 112 submissions identical. A
[second question about earlier pairs](ocelot-corresponding-rows.md#results-on-the-inspected-examples)
later completed the two partial OzmaOS changes. Both had been
inspected when designing that question.

For the 14 trials in the seven header-marked groups, the literal
replacement matched 12. The graph asked for a unit in all 14.
The repeated edits to generated files remain a better fit for
literal replacement in these trials.

### Repeat the single-file comparison

Use the [directory inputs](ocelot-directory-history.md#repeat-the-comparison)
in `$work/tasks` and the two-file submission in `$work/first`.
We used the two-file submission at `655b8a25`. To repeat the baseline
use the same evaluation files with the earlier graph.

```bash
one=evaluation.repository_coding.directory_trial
python -m "$one" select "$work/tasks" "$work/singles"
python -m "$one" submit "$work/singles" "$work/trials"
python -m "$one" grade .. "$work/tasks" "$work/first" "$work/singles" \
  "$work/trials" "$work/one.json"
```
