# Editing only where two interpretations agree

30 December 2026. Start at `d5d95d03`. The
[scope study](ocelot-scope-question.md#result) found eight
constructed tasks where two plausible scopes had no useful
distinguishing site in the file. We still had evidence for
changes that belonged to **both**.

For example, the teacher swaps the arguments of two calls and
changes the callee. Both calls appear on the right of assignments.
A third call in another assignment fits either reading. An unrelated
standalone call stops the previous agent offering this third edit.
Removing that unrelated call can let the graph save just one of
the two readings. On a different file the choice might matter.

[Selective classification](https://jmlr.org/papers/volume20/17-147/17-147.pdf)
studies when to withhold a prediction given competing explanations.
[Choose, Don't Label](https://arxiv.org/abs/2604.08792)
uses questions to distinguish behaviours shared by groups of
programs. Try a narrower form here. Separate the question about
a specific site from evidence that both interpretations support
a change elsewhere.

## Plan

```mermaid
flowchart LR
 A[Two accounts of the same examples] --> B[Compare the fields and their boundaries]
 B --> C{Does an actual match distinguish them?}
 C -->|Yes| D[Ask about the occurrence as before]
 C -->|No| E[Keep both requirements on the lesson]
 E --> F[Observe both memberships on each new input]
 F --> G[Consider only the shared occurrences]
 G --> H[Reparse and verify membership]
 H --> I[Restart and try a file that separates them]
```

1. Use the existing graph operations. Require the same examples,
   result fields, value routes and expansion of children. Show
   which interpretations remain. A rendering order must never
   decide where the edit applies. Keep a real disagreement open
   for the existing question. Do not infer agreement from missing
   observations, from equal counts or from spelling alone.
2. Test new occurrences where just one interpretation holds. Cover
   counterexamples, explicit targets, nested calls, another document,
   removal of evidence and save and restore. Check another kind of
   record too. Do not let an explicit address widen the lesson.
3. Compare with the [previous 135 first responses](../evaluation/reports/ocelot_native_20261229/frame-auto.json)
   using the [same protocol](ocelot-scope-question.md#reproduce-the-study).
   Check every patch and question, including the 69 controls. Run
   both sets of scope answers separately. Expect no change to the
   six historical files with work left. The 35 missing sites in
   the eight ties are a development target.
4. Freeze the rule and try a different edit on a new file after
   restart. Exercise both the CLI and the coding profiles. Check
   the effect of removing the relevant rule. A joint match can
   still be wrong about intent and behaviour.

## Result

The [graph](../scripts/practice_scope.py) keeps both names when
the same demonstrations and child readings explain the same change.
If a matching occurrence actually separates the readings, it still
asks [the original question](ocelot-scope-question.md#try-the-question).
If an unrelated occurrence is the only difference, the graph
requires **both roles on the same node**. It also remembers the
pair when the ranges coincide throughout the teaching file.

The [reader](../domains/code_practice.py) exposes outermost roles
for each node. The first name in sorted order supplies a coordinate
system for reading and rendering the patch. Both roles constrain
the predictions, including at a site named explicitly by the teacher.
The graph checks the link to the original comparison and the roles
on the teaching evidence. The reader checks the roles again after
rendering. To teach a wider lesson, supply examples that make the
wider intent clear.

One early check exposed two gaps in reading the observations.
A false child depth could discard a contender before the tie.
Two copies of a name could look like two different interpretations.
We now check the supplied expansion length before ranking and
require two distinct names. The [tests](../tests/test_practice_scope_migrated.py)
include a parcel inventory, missing evidence and removal of the rule
that keeps the two roles.

### Repeating the comparison

We froze the learner at `1add080e`. The
[first submission](../evaluation/reports/ocelot_native_20261229/shared-auto.json)
used the same 135 workspaces. The
[second submission](../evaluation/reports/ocelot_native_20261229/shared-answers.json)
used the earlier scope teacher and its opposite, starting each
from the original observation. The separate editor was hidden.

| Selection | Complete | Partial | Withheld | Wrong | Exact sites | Controls changed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Recorded, all three runs | 1 | 0 | 5 | 0 | 1/10 | 0/9 |
| Constructed, automatic | 32 | 10 | 18 | 0 | 171/331 | 0/60 |
| Constructed, eight yes and two no | 38 | 14 | 8 | 0 | 249/331 | 0/60 |
| Constructed, each answer reversed | 32 | 15 | 10 | 3 | 192/331 | 0/60 |

Compared with the [previous version](ocelot-choose-a-frame.md#repeat-on-the-same-files),
all 15 recorded and 96 constructed responses were unchanged.
Twenty-four responses now identify the two shared roles. Eight
gained a patch, five complete and three partial, worth 35 exact
sites. Three responses gained a question about a possibly fixed
value. We left these unanswered. No previous patch changed.
After the ten expected scope answers, **all 135 patches**,
including the empty ones, matched the [supplied view](../evaluation/reports/ocelot_native_20261229/structure-fields.json)
byte for byte. This is an inspected set with simulated answers.

### Try a separate operation

From an Ocelot checkout with the [practice dependencies](ocelot-native-learning.md#environment-for-the-history-exercises)
run the following in Bash. The two edits add a comparison threshold.
The call in the assignment is a control.

```bash
set -eu
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
printf 'if ready(a): log(a)\nif ready(b): log(b)\n' > "$repo/before.py"
git -C "$repo" add before.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org \
  -c commit.gpgSign=false -c core.hooksPath=/dev/null commit -qm original
printf 'if above(a, 2): log(a)\nif above(b, 2): log(b)\n' > "$repo/before.py"
cli=(python -m scripts.ocelot_code --root "$repo")
"${cli[@]}" --file before.py --learn-edits --unit auto \
  --save-session "$work/agent" --json > "$work/shown"
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/shown")
printf 'if ready(row[i]): show(i)\nx = ready(m)\nif bool(ready(p)): show(p)\n' > "$repo/next.py"
"${cli[@]}" --file next.py --load-session "$work/agent" --recall-edits "$lesson"
```

After restart only the first line changes. The conditional test
and the outermost call both have to be the same expression.
In the [subsequent exercise](../tests/test_practice_scope_migrated.py)
at `6647a40f` we ran an exact, known function before and after
applying that proposal to a temporary copy. The number of accepted
items in `[1, 2, 3]` fell from three to one. A compound guard,
a nested call, a separate assignment and the result on `[0, -1, 5]`
all stayed the same. The teacher supplied the comparison and its
threshold. The graph learned where to use them.

## One more answer

Freeze the graph at `1add080e`. Twenty questions remain after
the scope answers. Fourteen offer the [existing choice between
carrying a value, fixing it and keeping the input](ocelot-edit-questions.md).
Both teacher examples can use the same value in a position a
later call will vary. In the constructed exercise, the instruction
is always to swap both arguments. The rule for this comparison
is therefore to answer **carry** on all fourteen. Six questions
about possible interference with a local name have no such
answer. Leave those open.

Restore the same saved agent twice more for each question and
try the other two replies. Grade all three against the **same**
target. Report a lost suggestion, a misplaced edit or a refusal
even if the answer itself was wrong. Keep the first scope reply
fixed, preserve all unqueried files and give the replays no
expected source. Include the previous demos and scope answers
in the cost. Count the number of distinct files that needed
either answer. This compares reactions to instructions on the
same development tasks.

At `f0fb5da7` we rechecked the scope submission. Its full
manifest was byte identical. Then we [tried the three replies](../evaluation/reports/ocelot_native_20261229/shared-choices.json).
The teacher gave 120 demonstration edits on the 60 constructed
files with work left, ten answers about scope and fourteen
about fields. Three files received both kinds of answer. This
makes **24 answers across 21 files**. No site list was supplied.

| Constructed files | Complete | Partial | Withheld | Wrong | Exact sites | Controls changed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Before field answers | 38 | 14 | 8 | 0 | 249/331 | 0/60 |
| Carry the new argument | 50 | 5 | 5 | 0 | 302/331 | 0/60 |
| Fix the demonstrated value | 38 | 5 | 5 | 12 | 196/331 | 0/60 |
| Keep the original call | 38 | 14 | 8 | 0 | 237/331 | 0/60 |

There were 64 suggested sites across the fourteen queried files.
Carry kept all of them and added 53. Fixed retained the addresses
and added 43, but twelve files now had a wrong change. A wrong
file earns zero sites. Keep lost twelve suggestions in four files
as the exception could also apply elsewhere. No replay refused.
All 121 unqueried responses stayed identical. This includes the
historical exercise, still one of six, and all 69 controls.

The remaining **29 misses** with carry split into three groups.
Two pairs of demonstrations differed in layout and failed to
select a unit, costing sixteen sites. Six more calls had different
spacing or punctuation. Seven suggestions were withheld because
of a local name. Keep the safeguard.

After [reproducing the scope study](ocelot-scope-question.md#reproduce-the-study)
with this revision, use the directory containing the clarified replies.

```bash
python -m "$module.scope_question" fields "$out/inputs" "$out/second" "$out/third"
python -m "$module.select_structure" grade "$out/grade" "$out/third" "$out/third.json"
```

The instructor knew every constructed transformation. These
numbers measure supervised transfer of a particular kind of
change in actual source files. They say little about how quickly
a developer could solve a new ticket with Ocelot.

The [next comparison](ocelot-keep-layout.md) tests what happens
when the text between the values varies across examples.
