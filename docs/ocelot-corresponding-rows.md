# What else needs to change when a row is added?

30 December 2026. Start at `67c758e1` with the existing
[linked edits](ocelot-linked-edits.md). The teacher can already
show two first edits, two follow-ups and where to apply the next
change. Sometimes a file already contains dozens of examples.

## Evidence and limits

Two inspected [single-example previews](ocelot-choose-a-unit.md#an-example-without-a-grammar-name)
reproduced the first part of an OzmaOS change. They added one
or two names to an ordered list. The other part of each change
added corresponding lines elsewhere. The parent file at
`d9bbb9d3` has 37 earlier pairs. At `79f5222d` it has 41.

[A Structural Model for Contextual Code Changes](https://arxiv.org/abs/2005.13209)
asks what comes next in a partial edit. [Next Edit Prediction](https://arxiv.org/abs/2508.10074)
uses recent edits and the surrounding code. A [study of editing in
Copilot](https://arxiv.org/abs/2611.33314) uses the same representation
for nearby and distant edits. We can ask the narrower question of
whether a relation observed inside one document predicts both the
location and the contents of a further change. A historical match
does not show why the rows belong together.

## Plan

```mermaid
flowchart LR
 A[Original and working rows] --> B[Find a single insertion]
 B --> C[Compare complete runs of earlier rows]
 C --> D[Learn a binding from every aligned pair]
 D --> E[Replay all pairs and check each added row]
 E --> F[Ask about a unique continuation]
 F --> G[Reload and confirm against the same file]
 G --> H[Check the patch and the resulting behaviour]
```

1. Use the same graph operations as the other practice lessons.
   Present typed fields, line boundaries, indentation and syntactic
   context. Keep the search, pairing, learning, refusal and question
   in the graph. No language-specific templates or names.
2. Test first on records outside programming. Require agreement
   across all prior rows, a variable shared across the two roles,
   distinct examples and a unique placement. Try duplicates,
   inconsistent order, changed constants, an ambiguous destination,
   edits at both ends, multiple additions and an already updated file.
3. Exercise the CLI on a small Python example. Test the old and
   proposed behaviour on new inputs. Include a changed file after
   the question and a missing graph rule. No file writes by Ocelot.
4. Start the two OzmaOS trials with the **saved partial patches**,
   without copying any line from the historical result. Give no
   grammar, mappings or addresses. Count an approval as assistance.
   Compare the whole files, then try again on the completed versions.
   Keep both cases as development examples.

## Try a lookup table

In Bash, start in the Ocelot root with the
[coding dependencies](ocelot-coding-ability.md#learn-from-a-working-edit).
Here the first edit adds a colour to a list.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
cat >"$repo/paint.py" <<'PY'
names = [
    "red",
    "green",
    "blue",
]
# Use the lookup table.
lookup = {
    "red": ("colour", "red"),
    "green": ("colour", "green"),
    "blue": ("colour", "blue"),
}
PY
git -C "$repo" add paint.py
git -C "$repo" -c user.name=demo -c user.email=demo@example.invalid commit -qm palette
sed -i '3i\    "gold",' "$repo/paint.py"
run=(python -m scripts.ocelot_code --root "$repo" --file paint.py --explain)
"${run[@]}" --learn-edits --follow-rows --save-session "$work/state" --json \
  >"$work/review.json" || test "$?" -eq 2
question=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["request_id"])' "$work/review.json")
```

Ocelot compares the earlier sequences beginning at lines 2 and 9.
It asks whether to insert `"gold": ("colour", "gold"),` at line 10.
The name varies between pairs and occurs twice in each lookup row.
The label `"colour"` stays the same. The review contains no patch.
Inspect it before asking for the preview.

```bash
"${run[@]}" --load-session "$work/state" --answer-edit "$question" use \
  --save-session "$work/accepted" --json >"$work/edit.json"
python -c 'import json, sys; sys.stdout.write(json.load(sys.stdin)["patch"])' \
  <"$work/edit.json" >"$work/edit.patch"
git -C "$repo" apply --check "$work/edit.patch"
cat "$work/edit.patch"
```

`keep` declines the insertion. Both commands leave the working file
alone. Each load restores the saved state. In one live state only
the first valid answer counts. If the file has changed, ask again.
The [tests](../tests/test_practice_rows_migrated.py) compare the actual
lookup on the original and proposed tables, including line endings
and a missing final newline.

## What if a check fails?

Suppose an older client can handle only three colours. In
[the CLI test](../tests/test_practice_rows_migrated.py) we apply
the diff to a temporary copy and read the two tables again. The
lookup for gold now works. Red, green and blue keep their old
values. The capacity check that used to pass now fails.

[Report both runs](ocelot-check-feedback.md#record-a-check) with
the request ID in `edit.json` and session `accepted`. Save the
returned state and load it for the next comparison. The graph
retains the regression and gives the comparison ID instead of
offering that insertion again. This also applies to another question
opened before the report. A different path or different contents
need fresh evidence.

Only an approved preview can receive reports. The graph checks
the path, the old and new digests, the patch, the earlier question,
the answer, the suite and the names of the checks. It cannot verify
the truth of an external report. It learns a reason to withhold
that exact proposal. It still needs instruction to fix the capacity
problem.

## What the graph learns

The [reader](../domains/row_practice.py) supplies each line's
indentation, ending, enclosing syntax and typed fields. The
[graph](../scripts/practice_rows.py) finds the single insertion,
then asks which uninterrupted sequences have the same length as
the source had before the edit. It requires 2 to 64 distinct
examples. It learns from all pairs in order. Every varying value
in the input has to reappear in the output. Every output must be
either a constant or explained by a source field. Repeated values
must still agree. One possible destination can lead to a question.
Two lead to a list of starting lines and no patch.

This relation explains the examples in the current file. It carries
no claim that similar-looking rows elsewhere represent the same
concept. The graph drops the input rows and retains its decision,
relation and the working snapshot digest. The reader checks that
the proposed file parses and reproduces every expected field and
its surroundings. A parser cannot establish that two tables should
stay in sync. That decision still needs a reviewer.

## Results on the inspected examples

The [replay](../evaluation/reports/ocelot_native_20261229/one-rows.json) started with all
112 [one-example trials](ocelot-choose-a-unit.md#repeat-the-single-file-comparison).
It tried the extra comparison on **every nonempty patch** after
accepting any earlier question. The system saw the parent file and
the result of independently applying the saved patch. It did not see
the historical result at prediction time.

| Unmarked trials | Complete file | Different file | No edit | Changed controls |
| --- | ---: | ---: | ---: | ---: |
| After the first answer | 5 | 4 | 89 | 0 of 98 |
| After the additional review | 7 | 2 | 89 | 0 of 98 |

Two of the nine previews led to a question. Accepting both after a
reload completed the two OzmaOS files below. Neither prompted a
third edit. The SDK change and a wrapping difference remained
incomplete. The other fourteen targets in marked batches still
received no patch. These are **development results**, including
two known examples, named targets and simulated approvals. Neither
OzmaOS file was executed.

| Earlier pairs | First insertion, working lines | Proposed lines | Full file |
| ---: | --- | --- | --- |
| 37 | 74 | 117 | exact |
| 41 | 80–81 | 128–129 | exact |

Continue from the [single-file comparison](ocelot-choose-a-unit.md#repeat-the-single-file-comparison)
in a separate shell. Its `$work` is unrelated to the palette demo.

```bash
python -m "$one" follow "$work/singles" "$work/trials" "$work/rows"
python -m "$one" grade .. "$work/tasks" "$work/first" "$work/singles" \
  "$work/trials" "$work/rows.json" --rows "$work/rows"
```

## Next comparison

Use the five [pinned histories](../evaluation/repository_coding/mixed_history.py).
Within the latest 1,500 first-parent revisions of each project,
exclude the directory study and commits recorded by `4b60edc7`.
Take parent files with 1 to 64 additions and no deletions, subject
to the same file and subject filters. Supply just the first
contiguous insertion. Keep all remaining edits out of the input.

1. Split by revision within project. Set aside the newest third
   before looking at results. Keep duplicates out of both sets.
2. Count each unchanged remainder as a control. For the rest,
   compare whole files with the historical versions. Report the
   number of questions and count every simulated acceptance.
3. Run the same graph on both sets, then inspect misses. Distinguish
   parse failures and low coverage from wrong edits. Keep aggregate
   scores separate from the two development examples above.

## What the first 442 files showed

The [earlier files](../evaluation/reports/ocelot_native_20261229/insertions-earlier-first.json)
gave zero complete predictions on 190 unfinished files. Of the
252 already complete files, none received a suggestion. The one
question followed a pair of counters. It would have updated a
third at the same point, although it was used in a different
operation. **Agreement can describe a coincidence.**

In 111 of the unfinished files the first edit was outside the
supported insertion shape. Another 51 lacked a suitable earlier
sequence. The reader had a specific blind spot here. On a line
like `import red`, it could present the word `red` twice, as an
input and as the name of its enclosing scope. This made otherwise
comparable lines such as `import blue` appear to have different
surroundings.

The first graph for both partitions was frozen before scoring.
For the next trial, distinguish declarations contained in the
observed line from names inherited from outside it. Expose the
local name with its field and grammatical role. Keep the outer
names. Test on ordinary records, import lists and class declarations
and check that mismatched ancestors still stop the comparison.
Repeat the complete earlier partition before scoring this change
on the newer partition. Record the controls alongside any gains.

## A possible destination in a longer list

The earlier SDK sample at `e137cf9f` has nine consecutive
declarations. Their names occur once each among 79 entries in
another list. The lists are in different orders. Comparing entries
by position cannot recover the correspondence.

[Auto-Join](https://www.microsoft.com/en-us/research/publication/auto-join-joining-tables-leveraging-transformations/)
studies how to align information across tables.
[TRACE](https://arxiv.org/abs/2604.12220) distinguishes subsequent edits with
a mechanical connection from those that need a wider interpretation.
[VS Code's experience with distant edits](https://code.visualstudio.com/blogs/2026/02/26/long-distance-nes/)
describes the value of measuring where to suggest an edit separately
from what to suggest, including cases where no move is appropriate.

Test a restricted case with the existing graph operations.

1. Consider a longer candidate only when at least three different
   earlier source rows have unique counterparts. Look for a key
   shared by all those rows. Repeated uses of that key in the
   destination must agree. Expose source columns that this projection
   leaves out.
2. Check the contents against **all** earlier destination records,
   including those without a source row. The same shape and constant
   fields must hold throughout. Withhold a new key that is already
   present, and reject an ambiguous key.
3. Test order separately. Do the matched neighbours specify a
   single gap? Does an established ascending order specify a single
   gap for the entire insertion? Keep both explanations if they
   agree. Withhold the insertion on conflict or insufficient evidence.
4. Keep the comparison without a user answer patch-free. Test
   numeric keys, strings, declarations and a reversed document.
   Include competing destinations and disagreement outside the
   matched subset. Re-run both sets and compare controls before
   interpreting any extra proposals.

## Repeat the insertion comparison

Use the same [history inputs](ocelot-directory-history.md#repeat-the-comparison)
in `$work/tasks`. Each source file is at most 256 KiB. It must
already exist, use UTF-8 with LF endings and end in a newline.
The file's commit may have other changes. Only the first insertion
in the selected file goes into its working copy. We exclude repeated
pairs of original and working contents, retaining the first. The
[selector](../evaluation/repository_coding/insertion_history.py) reconstructs every byte from
the Git hunks before releasing a task.

```bash
rows=evaluation.repository_coding.insertion_history
python -m "$rows" prepare .. "$work/tasks" "$work/insertions"
for part in earlier later
do
  python -m "$rows" submit "$work/insertions" "$part" "$work/rows-$part"
  python -m "$rows" submit "$work/insertions" "$part" "$work/within-$part" --within
done
for part in earlier later
do
  for mode in rows within
  do
    python -m "$rows" grade .. "$work/insertions" "$part" "$work/$mode-$part" \
      "$work/$mode-$part.json"
  done
done
```

For comparisons across revisions, keep the evaluation package fixed
and give each run a fresh output directory. Use `03fdb0d7` for
the original row reader, `0cf3bcf6` for local names and `b0a4e81c`
for the longer lists and the comparison with `--within`. We ran
each prediction in a fresh process and used a 60-second timeout.
The runs used copies without Git history, with the key, the directory
inputs, the editor and the rule generators hidden. A 60-second
timeout counts as no edit. The grader reads the histories only
after submission and checks the task selection, saved hashes,
patch application and final bytes. None of the files in the sibling
histories run during prediction or scoring.

## After separating local names

The [reader](../domains/row_practice.py) supplies local declarations
as fields with their syntax groups. It keeps names of enclosing
definitions. The ordinary lesson still sees its original context.
The following table simulates accepting every single row question.
Each answer requires reloading the saved graph.

| Partition and reader | Complete file | Other edit | No edit | Unwanted on completed files |
| --- | ---: | ---: | ---: | ---: |
| [Earlier, original](../evaluation/reports/ocelot_native_20261229/insertions-earlier-first.json) | 0 | 1 | 189 | 0 of 252 |
| [Earlier, local names](../evaluation/reports/ocelot_native_20261229/insertions-earlier-roles.json) | 1 | 2 | 187 | 0 of 252 |
| [Newer, original](../evaluation/reports/ocelot_native_20261229/insertions-later-first.json) | 1 | 0 | 66 | 0 of 149 |
| [Newer, local names](../evaluation/reports/ocelot_native_20261229/insertions-later-roles.json) | 1 | 0 | 66 | 0 of 149 |

On the earlier partition the extra correct edit and the extra
incorrect edit were in Ozma. Once the names were visible as fields,
Ocelot could see two related lists. Knowing that two entries belong
together did not always identify the intended gap. Both runs got the
same newer file right. It was the OzmaOS file from the development
examples, this time in revision `d53d47f5` with 46 earlier pairs.
Revision separation does not imply file separation.

## Longer lists and a comparison with whole units

At `b0a4e81c`, allowing a longer destination added one complete
SDK file in the earlier set. **There was no further gain on newer
files.** The extra suggestion on Ozagia `f63c0e2a` included a line
present in the final version, but three more insertions were needed
after the demonstration and the file was incomplete. A different
Ozma edit added the intended declaration in the wrong place. Both
count as other edits.

| Set and command | Questions | Approvals | Complete | Other edit | No edit | Unwanted on completed files |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Earlier, `--follow-rows`](../evaluation/reports/ocelot_native_20261229/insertions-earlier-keyed.json) | 5 | 5 | 2 | 3 | 185 | 0 of 252 |
| [Earlier, `--within`](../evaluation/reports/ocelot_native_20261229/insertions-earlier-within.json) | 146 | 5 | 1 | 1 | 188 | 3 of 252 |
| [Newer, `--follow-rows`](../evaluation/reports/ocelot_native_20261229/insertions-later-keyed.json) | 2 | 2 | 1 | 1 | 65 | 0 of 149 |
| [Newer, `--within`](../evaluation/reports/ocelot_native_20261229/insertions-later-within.json) | 45 | 1 | 0 | 0 | 67 | 1 of 149 |

The files and first edits are identical across all four versions
of each partition. Questions and approvals include controls.
Complete, other and no edit count unfinished files only. For
`--within` we accepted a sole question offering a provisional
edit. We never chose among locations. Neither command produced
an edit without assistance.

The one complete `--within` result concerned an Ozma test at
`336c3c76`. It was a different file from either of the two row
matches. The four unwanted changes came from accepting a sole
trial on a complete file. Finding one location for a plausible
repeat gives no guarantee the change belongs there.

## Check a change of owner

The parser already supplies the names of enclosing constructs.
Each of the four unwanted repeats crossed a name. For example,
the graph saw a field inside `AudioStream` and asked about
adding it to `AudioEndpoint`. In the complete Ozma test, the two
functions had different names, but both initializers constructed
`WebRtcConfig`. The comparison should start with the structure
that owns the edit.

1. In a trial from one example, identify the innermost named
   owner on each side from the observed context. Keep the owner
   and its kind together. Test a shadowing inner name, a missing
   name, an unchanged inner name and a changing outer name.
2. When the owner changes, ask the teacher to identify the intended
   site. Preserve the need to confirm the exact edit afterwards.
   No automatic edits, changes to the parser or language exceptions.
3. Check a different language and pure records. Remove the evidence
   and verify that the result changes. Compare the full history and
   check the older single-file trials for gains and losses.
   Treat both partitions as inspected from here on.

As a separate diagnostic we supplied all selected paths in each
of the 97 earlier commits that contributed multiple files. We
used the first insertion in the alphabetically first path, included
the path in each row form and asked the graph to compare them in
that order. No review identified another file. The only suggestion
was the same counter as before. Of the other 96 groups, 62 failed
the insertion requirement, 15 lacked examples, 18 had no matching
run and one exceeded the limit on candidate runs. Supplying extra
files alone did not address those failures.

### When one neighbour is too little

The first attempt treated every change of owner as a reason to ask
for a location. It blocked four tests for replacing code in a second
function. Narrowing it to insertions recovered those cases, but
blocked a test with the very same statements on either side.

The [graph](../scripts/gen_binding_transfer_seed.py) now uses the
name nearest the insertion. If only a single example supports
adding a sibling, it asks for a location before crossing to another
owner. An intact child to the right and an identical preceding
sibling with the same separator can still justify a question in
another owner of the same kind. Substitutions in the right child
do not qualify for this exception. All these trials need review.

For example, in [the Python exercise](../tests/test_practice_units_migrated.py)
the teacher adds `log(order)` before `show(order)` in `price`.
The function `review` also calls `show(order)`, but the preceding
call differs. Ocelot supplies the two function names and the
address. With `--recall-edits ID --within --target-site 8:5`
on the saved lesson the teacher gets the actual edit for review.
Only then can `--answer-edit REQUEST use` produce a patch.

This depends on the reader exposing a name. It cannot establish
whether a name refers to the same definition in another module,
or whether the enclosing operations mean the same thing.

### Choosing an exact location

One SDK demonstration extended a tuple. The graph found a similar
location in another function. The first explanation grouped four
possible sites under the name at the first of them, though some
sites were in different functions. The explanation now lists the
file, line, column, enclosing name and whether the neighbouring
record agrees exactly for each site. A matching neighbour alone
does not give permission to copy.

In `workspace_peer.py` only `197:50` of the four sites had the
demonstrated neighbour `"money"`. Asking again with
`--target-site 197:50` recovered the option to add `"quantity"`.
That was a location we supplied after inspection. Even after
approval it would leave the import and two validation changes
undone. In a [separate exercise](../tests/test_practice_units_migrated.py)
the reviewer distinguishes two columns on one line from another
occurrence on the same line number in another file. Only the
chosen column changes after a restart.

### Results with the owner check

We repeated the same rule for answering `--within` questions on
the same inputs at `a2e28e11`. Both sets had already been inspected.
All four unwanted edits on completed files disappeared. This
replay gave one complete file across 257 unfinished files, the
same as before. It took three more questions overall. A human
answering more of those questions could change both counts.

| Partition | Questions | Accepted | Exact | Other | Missed | Unwanted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Earlier](../evaluation/reports/ocelot_native_20261229/insertions-earlier-owner.json) | 149 | 1 | 1 | 0 | 189 | 0 of 252 |
| [Newer](../evaluation/reports/ocelot_native_20261229/insertions-later-owner.json) | 45 | 0 | 0 | 0 | 67 | 0 of 149 |

On the separate [112 transfers](../evaluation/reports/ocelot_native_20261229/one-owner.json)
the graph kept all five complete unmarked trials, reduced other
changes from four to three and still left all controls alone.
It lost the partial SDK prediction above. In one other trial the
explanation changed but the file did not. The fourteen marked
trials produced no changes.

On `4b98ce41` we repeated the same 658 submissions with
`--within` and the 112 transfers. Every recorded response
matched `a2e28e11` byte for byte. The guided
[VM exercise](ocelot-insertion-context.md#check-before-crossing-to-another-owner)
exposed a separate cost of the extra question.
