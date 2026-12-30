# Can two examples teach a change across a directory?

After [the supervised changes](ocelot-integration-review.md), how much
could Ocelot do with only two edited files? A directory can contain
several unrelated changes in one commit. The graph may have to ask a
question or leave files alone. A missed file need not have been predictable.

## Plan frozen before reading the selected examples together

1. Select by history metadata. Set aside the newest third of eligible
   commits per project, rounded up. Keep all groups of a commit together.
2. Freeze the initial learner at `cc13b469`. Run all four methods on both
   splits. Save predictions before grading. Keep the newer split closed.
3. Grade the older split. Investigate omissions, wrong changes and requests
   for guidance. If we find a transferable gap, express the skill in graph
   rules. Test on examples independent of these projects, including cases
   where superficially similar code must stay unchanged.
4. Freeze the revision and repeat under the same conditions. Then open
   the newer split. Keep first results and subsequent guided trials distinct.

These are historical examples. Earlier exercises and prior reading may
overlap even with the newer split. Count exact revision mentions in the
Ocelot evaluation and handoff record at `cc13b469` as one lower bound
on overlap. Do not infer an independent ticket success rate.

## Selection and information available

Use the five [pinned tips](../evaluation/repository_coding/mixed_history.py)
and the first 1,500 commits along each first-parent chain. Require one
parent. Use Git's line counts with rename detection off and the existing
[study exclusions](../evaluation/repository_coding/transfer/sibling_history.py)
on subject and changed paths. Group by direct directory and exact suffix
for Python, Rust, JavaScript and shell. Require at least three ordinary
files present at both revisions with at most six lines added and six
removed each, with some text change. Use the existing simple source path
alphabet and at most 256 KiB per file. No filtering by shared content,
similarity, test success or whether the edits can be taught.

Show the first two qualifying paths in byte order, complete before and after.
If the changed lines in a demonstration fall outside the study, record
the exclusion. Withhold all other changes, messages, target counts and
locations. Present every other eligible **parent** file in that directory
with that suffix in byte order, in pages of at most eight files and 128 KiB
(a larger file gets its own page). Reload the same saved lesson on each
page. A refusal, parse failure or unsupported lesson leaves the inputs
unchanged. Report these outcomes. Use a 60 second budget per teaching
request or page. No models, sibling working copies, builds or execution
of project code. Hide the separate Rust editor.

## Comparisons

- Run the existing working file API with lines, automatic syntax units
  and automatic windows within units as three separate learners.
  Give no answers or locations. Record questions separately. Also measure
  the effect of approving the first offered group where that question
  exists. This is a simulated answer, never an automatic success.
- For a text baseline trim the longest common prefix and then the longest
  common suffix from each pair. Require the identical nonempty removed
  string and identical replacement, and require replacing all occurrences
  to reproduce both examples. Apply that replacement to every input.

Count remaining small edits reproduced in full, wrong changes to those
files, changes to untouched files, and changes to other edited or deleted
files separately. Credit a complete group only if every remaining small
edit matches and the method leaves all other files alone. Break down by
project and group so one large batch cannot stand in for generality.
Report location and exact content separately. Matching a historical
file is evidence of reproduction only. We do not know whether a different
edit would have been acceptable.

[TRACE](https://arxiv.org/abs/2604.12220) distinguishes syntactic from
semantic reasons for subsequent changes. Our question is how far two
examples alone carry the former. The [VS Code account of distant edit
suggestions](https://code.visualstudio.com/blogs/2026/02/26/long-distance-nes/)
motivates keeping location and content separate.
[Time-consistent repository evaluation](https://arxiv.org/abs/2603.26137)
motivates fixing the parent snapshot and holding the prompt constant.
The two demonstrations here deliberately reveal part of the later change.

## Repeat the comparison

Use the [practice environment](ocelot-native-learning.md#environment-for-the-history-exercises)
with the five repositories beside Ocelot. Run the commands at a revision
with the study driver. The initial learner at `cc13b469` is unchanged
through the commit adding this driver. Use separate new directories for
the initial and revised submissions. Allow space for about 134 MiB of
private source snapshots plus the local patches. Keep these out of Git.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
export PYTHONPATH="$PWD:$PWD/runners/dsl/python:$PWD/../ozagia/src"
work="$(mktemp -d)"
study=evaluation.repository_coding.directory_history
python -m "$study" prepare .. "$work/tasks"
python -m "$study" submit "$work/tasks" "$work/first"
python -m "$study" grade .. "$work/tasks" "$work/first" earlier "$work/earlier.json"
```

`prepare` prints the SHA-256 digests of `keys.json` then `inputs.json`.
For this study they are
`4620408cf539182d65a5ae39d9359edc87549fb1d659e4316dd13747617db4b3`
and `372918642bcccad4f81e0fb6dfc186249ad0c91aa614a672a7e9f2510f171e3e`.
The submission step reads the latter and the named inputs only. Each
request runs in a fresh process. Each patch is applied under a temporary
directory and checked against the proposed file digests. The study run
also used a private network namespace and home, with `keys.json` and
`runners/coding` masked. The commands above work without those mounts.

The grader verifies the recorded input and prediction digests before
comparing the selected split. After freezing the second submission, grade
both with `later` in place of `earlier` and distinct report paths.
`+first` means a separate one-answer trial on each page with a group
offer. It does not answer other kinds of questions.

## First results on the older commits

[Initial report](../evaluation/reports/ocelot_native_20261229/directory-earlier-first.json).
There were 89 groups from 81 commits. We reserved 30 groups and
graded 59. Fifty of the 59 were already mentioned at the pinned
baseline. Three pairs of examples fell outside the study, removing
seven small edits. This left 56 groups and 4,134 parent inputs.

| Method | Complete groups | Exact small edits | Other edited paths touched | Unchanged paths touched |
| --- | ---: | ---: | ---: | ---: |
| Replace text | 3 | 185 | 2 | 0 |
| Lines | 4 | 186 | 2 | 0 |
| Automatic unit | 3 | 6 | 0 | 0 |
| Within unit | 0 | 0 | 0 | 0 |

There were 394 remaining small edits, 83 other edited paths and
3,657 unchanged paths. Where a method touched a small edit it got
the bytes right. No method found all the edits. There were no group
offers. The other questions went unanswered.

**The seven large generated batches account for 185 of the 186 line
matches.** They were all Ozagia changes. After seeing this effect we
added a diagnostic based on the first example’s original header.
The first 512 characters, lowercased, must contain `generated by`,
`auto-generated` or `do not edit`. Regrading with the diagnostic
left all original counts and digests unchanged. An unmarked file
can still be generated. On the other 49 groups there were 112 small
edits. Automatic units reproduced six in full and completed three
groups. Lines reproduced one. The other methods reproduced none.

Forty groups had line insertions or deletions that the line reader
could not accept. Two more hit other input limits. The automatic
reader reached a supported lesson on seven groups. Its range
comparison exceeded the observation budget on ten. In 39 groups
the graph needed more information about the unit. Some examples
show entirely different operations. We retain these in the results.

## Next experiment on the older groups

In Ozma, one pair of examples adds the same member to two records.
Answering `carry` can preserve existing values that vary from the
examples. It can also insert the member into an unrelated type with
the same number of fields. Can the graph use stronger evidence?
[Refazer](https://arxiv.org/abs/1608.09000) learns syntax-based edits
from worked changes. [Getafix](https://arxiv.org/abs/1902.06111)
uses context to guide application. Here we can check a specific
context directly, including when an example keeps its entire input.

1. Read the names and locations of members and any explicit record
   type. Keep the choice of operation and scope in the graph.
2. Require two distinct demonstrations on the same ordered names.
   Try inserting one identical member. Reproduce each changed
   record in full, retaining every earlier value.
3. Apply to a new record with matching names and type. Read back
   the result. Test unrelated names, duplicate keys, another type,
   protected sites, changed evidence, a restart and repeated use.
4. Compare on the older groups first. No new instructor choices in
   the automatic run. Keep the newer split for the frozen revision.

## A member shared by two changes

In `315e12d4` the reader reports ordered labels, spans and their
enclosing construct. A Rust record also has an explicit type spelling.
These are [syntax observations](../domains/code_practice.py). The
[graph rules](../scripts/practice_members.py) compare those observations,
withhold the edit when the evidence disagrees and propose the result
when it can be replayed. That same comparison works with a
[signal board](../tests/test_practice_members_migrated.py) whose values
are lists of colours. It needs no parser in that case.

### Try two examples

```python
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from substrate.world_adapter import WorldAdapter

before = "a = {'x': one, 'y': 2}\nb = {'x': two, 'y': 5}\n"
after = before.replace(", 'y'", ", 'z': UP, 'y'")
fresh = (
    "c = {'x': at(i),'y': 8,}\n"
    "d = {'a': 1,'y': 2}\n"
    "def f(UP):\n"
    "    c = {'x': left, 'y': right}\n"
)
with TemporaryDirectory() as directory:
    saved = Path(directory) / "agent"
    with closing(WorldAdapter(seeds=())) as agent:
        demo = agent.preview_working_edits("axes.py", after, parent=before, unit="auto")
        assert demo["method"] == "member"
        lesson, = demo["lesson_ids"]
        agent.save(saved)
    with closing(WorldAdapter.load(saved)) as agent:
        result = agent.preview_working_edits("plot.py", fresh, lesson_id=lesson)
        print(result["patch"], result["questions"])
        assert result["changed"] == [1]
        assert "+c = {'x': at(i),'z': UP,'y': 8,}" in result["patch"]
        assert any(q.get("exception") == "reserved" and q.get("line") == 4
                   for q in result["questions"])
```

The target keeps its call, number, spacing and final comma. An object
with a different key stays unchanged. The local meaning of `UP` inside
`f` causes the graph to withhold the insertion there. Withdrawing an
example or presenting contradictory evidence invalidates the old
prediction. The preview leaves the working files untouched.

At least two existing members must reveal a separator. The graph
requires one ordered list of unique names and an identical addition.
It reconstructs each complete demonstration before trusting the change.
It rejects inconsistent separators within the target. Syntax readings
that expose the members can supply this evidence. A whole opaque body,
a computed key, a spread and an unlabelled list cannot. The Python
reader includes names inside opaque values in the check for local
capture. For JavaScript and Rust we have syntax, with no proof of what
a name refers to. Matching key names and type spelling still needs review.

On four inspected Ozma groups (`2f07a59a`, `a7586a34`, `8b951aff`
and `e14788b2`) automatic selection went from four to sixteen exact
edits out of seventeen. The remaining file changed an assertion.
Both the wider comparison and the separate figures for generated
files matter more than this development sample.

## What one answer buys

In the older Ozagia examples from `a12c5027` the two demonstrations
insert the same argument. The next file varies the input and the
expression that limits its size. [Teaching which values to keep](ocelot-paired-changes.md#keep-the-arguments)
is a different task from approving a group of sites.

Freeze the fourth learner at `aa521532`. Keep all its automatic scores
and the original first-group experiment unchanged. Before opening
the newer results, add one separate experiment on its automatic
grammar choice.

* Use the first page with a question in input order. If the first
  question offers `carry`, answer it exactly once for that directory.
  That means retaining the new input's differing values. Never
  switch choices after seeing a failure or look for an easier question.
* Compare that page's original question and patch to the frozen run.
  Save the answer and load it afresh to preview every other page.
  Count changes on the question page separately from what transfers.
  Keep the original result if no such answer was possible.
* Score the same files. Report any added wrong changes and the number
  of answers. A fixed response to the first question can be mistaken.
  This measures the effect of a specific choice, with no claim that a
  person would make that choice or that a directory is complete.

### An answer that makes a lesson worse

The [member change](../evaluation/reports/ocelot_native_20261229/directory-earlier-members.json)
raised the automatic method from 6 to 18 exact edits on the
112 unmarked targets and from three to five complete groups.
No other files changed. [Learning two changes together](ocelot-paired-changes.md#change-both-places)
let the separate within-unit method find one file.

For a control, we tried [the same teacher response on the previous
learner](../evaluation/reports/ocelot_native_20261229/directory-earlier-paired-once.json),
`54a7df4a`. Just one group offered the question. The automatic result had
already reproduced the remaining Ozagia edit from `ba41b2fc`.
The examples added a keyword-only parameter to `staleness(self)`.
Choosing `carry` for a different method added the parameter to
`close(self)`. This is a bad instruction. It also led to fourteen
edits to unchanged files on fresh pages. The number of complete
groups fell from five to four. An automatic answer can cause lasting
damage even when the original examples were consistent.

### Follow-up before grading the newer groups

In this case, the original operand list has just one item and
the new list has several. The automatic reading at `aa521532`
still treats the whole list as a single field. Preserve that run.
Test whether the graph can identify one **role** being extended
when the number of items is different on both sides of an example.
Require the inserted items to have the same role, with at least one
peer already present. Retain the fixed cue outside that role.
Verify that different operations are left alone, that another input
for the right operation is still usable and that examples with genuine
variation of the operation remain teachable. Repeat the same automatic
and one-answer runs before opening the newer results.

At `aa521532` [automatic selection](../evaluation/reports/ocelot_native_20261229/directory-earlier-arguments.json)
reproduced 18 of the 112 unmarked edits. [The two answers](../evaluation/reports/ocelot_native_20261229/directory-earlier-arguments-once.json)
raised that to 19, at the cost of the same 15 unwanted files.
The new match was in the Ozagia group with `root=root`.
One group gained an exact match on the answered page. Neither
gained any exact matches on other pages. The number of complete
groups stayed at five because the other answer broke a correct group.

### What changed when the operation stayed fixed

At `4708e2fc` the graph could keep the operation fixed and vary
its arguments. It saw the same method in both examples. It no
longer offered a question about `close`. The [automatic result after
the two demonstrations](../evaluation/reports/ocelot_native_20261229/directory-earlier-roles.json)
was unchanged at 18 of 112. [One answer](../evaluation/reports/ocelot_native_20261229/directory-earlier-roles-once.json)
raised that to 19 with no other changes. Six groups were complete.
The seven files on other pages in the answered group all needed
to stay the same. This replay measures restraint after a restart.
It cannot establish that the answer would help on a new input.

[Constructed examples](../tests/test_practice_argument_roles_migrated.py)
show that Ocelot can apply an answer after restarting when the
arguments do change. These checks cover Python, JavaScript and
Bash. [Try a lesson](ocelot-paired-changes.md#keep-the-arguments)
and inspect which calls the question covers.

The last comparison before opening the newer results uses
`655b8a25`. It includes the [name binding fixes](ocelot-local-questions.md#a-name-bound-inside-an-expression)
for a regression in a separate exercise. Keep the method, the
selection and the one-answer procedure unchanged.

### Repeat the one-answer check

Use the [same setup](#repeat-the-comparison) on the revision you
want to measure. The driver at `8fd3cc42` accepts a sealed initial
run made on the same graph. It checks the original report and the
repeated teaching and page responses before saving the answer.
The first report includes the number of questions, the proposed
patch and file digests. It does not contain the wording of each
question. The comparison checks the fields the report retained.

```bash
python -m "$study" submit "$work/tasks" "$work/once" --answer "$work/first"
python -m "$study" grade .. "$work/tasks" "$work/once" earlier "$work/answered.json"
```

In the new report, `initial` should equal `predictions` from the
first report. `auto+carry` includes the original result on every
group with no answer. `transfer` covers just the groups with an
answer. `answered_page` includes every file on that page, whether
or not the question concerned it. `fresh_pages` contains the rest.

### Did the upstream checks need those changes?

We chose three already inspected successful pages for a
[check on Ozagia at `aa521532`](../evaluation/reports/ocelot_native_20261229/directory-controls.json). The [driver](../evaluation/repository_coding/directory_controls.py)
applies each frozen patch in a temporary directory. It requires
one complete match and no other changes on that page. The project
checks run on a separate copy of the pinned upstream files. For
each control, mount just the reproduced file from its parent instead.
Keep all the other upstream changes in place.

| Ozagia revision | What the graph reproduced | Checks passing with that file omitted | With it present |
| --- | --- | ---: | ---: |
| `ba41b2fc` | A new parameter in a test double | 1/3 | 3/3 |
| `48c74712` | An import and its use in a test | 10/11 | 11/11 |
| `a12c5027` | A keyword argument for the static reader, with one answer | 1/1 | 1/1 |

The checks for the first two cases exercise changes to the tests
themselves. Ocelot did not have to implement the production features.
The third check observes the file size limit. It missed the omission.
After seeing that result, we wrapped the existing reader to observe
a call on one ordinary Python file. Only the reproduced version passed
the expected root directory to the reader. This one observation does
not establish the full behaviour of the analyzer.

On Linux with Bubblewrap, use the following command on a one-answer
run that reproduces all three files. Without `--check` the command
verifies patch identity only. With it, pytest runs trusted historical
project code. The check never executes code from a prediction report.

```bash
python -m evaluation.repository_coding.directory_controls \
  ../ozagia "$work/tasks" "$work/once" "$work/controls.json" --check
```

## Results on the newer commits

**No improvement transferred in this comparison.** The [initial
learner](../evaluation/reports/ocelot_native_20261229/directory-later-first.json)
and the [last one-answer run](../evaluation/reports/ocelot_native_20261229/directory-later-roles-once.json)
both reproduced two of 42 unmarked edits with automatic unit
selection. Both matched one complete group. Neither touched another
edited file or an unchanged file. This is a small, historically
overlapping sample with many unrelated edits.

We opened the results after freezing all submissions. Of 30 groups,
21 had prior revision mentions. One excluded demonstration removed
one target. The 29 included groups contain 533 goals, 44 other edited
paths and 1,574 untouched paths. The diagnostic header marker splits
them as follows.

| Group | Remaining edits | Literal replacement | Lines | Automatic unit | Within a unit |
| --- | ---: | ---: | ---: | ---: | ---: |
| 21 unmarked groups | 42 | 0 | 0 | 2 | 0 |
| Eight marked groups | 491 | 489 | 489 | 0 | 0 |

Literal replacement and lines also changed two marked targets
incorrectly and touched six other edited paths. Neither touched
unchanged files. Within-unit review produced 387 questions and
no exact file. Automatic selection supported two groups, asked for
a unit on 18 and refused nine. Neither the group confirmation nor
the `carry` procedure got an opportunity to help.

In Ozma `fdcce92a` automatic selection recovered the one remaining
file. In `9f182c08` it recovered one of two. Neither revision had a
prior mention in the study inventory. The intervening graph versions
gave identical scores on every newer group. The final scope fixes at
`655b8a25` produced identical submissions to `4708e2fc`, including
all 89 groups in both the original and one-answer comparisons.
We retain one copy of those measurements. The [single-example
exercise](ocelot-choose-a-unit.md#what-one-demonstration-changed)
uses only older inputs and is outside these scores.
