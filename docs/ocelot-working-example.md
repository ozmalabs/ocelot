# Continue a change from the working file

27 December 2026. Starting at `ed960919`. The [worked line study](ocelot-worked-edit.md)
asked someone to retype two versions of the line. The Ozagia instruction
alone took 207 bytes. [GitHub Next's account of next edit suggestions](https://githubnext.com/projects/copilot-next-edit-suggestions/)
uses recent changes as context. Try the smallest useful version here.
A person edits one line, names the file and asks for a preview of the
remaining edits. Only compare two local snapshots. No editor history
service or background monitoring is needed.

## Try it

Build the editor as in [the coding guide](ocelot-coding-ability.md#try-a-change).
Here is an isolated example. Git records the starting version before
you change the first call.

```bash
demo=$(mktemp -d)
git -C "$demo" init -q
printf 'send(first)\nsend(second)\n' >"$demo/jobs.py"
git -C "$demo" add jobs.py
git -C "$demo" -c user.name=Example -c user.email=example@example.org commit -qm start
printf 'send(first, urgent=True)\nsend(second)\n' >"$demo/jobs.py"
python -m scripts.ocelot_code --root "$demo" --file jobs.py --repeat-edit --explain
```

The preview adds `urgent=True` to the second call. Omit `--root` to
work at the current Git root. The comparison uses `HEAD` or an
explicit `--revision` commit ID. The named file's current contents
include any staged changes still present there. Ocelot reads the
file once and never stages or writes it. Do not assume a match is
correct until you have reviewed the diff and run the relevant tests.

If a question names a scope, review the proposed sites. You can
rerun with one extra option such as `--instruction 'At 2 matches.'`
or `--instruction 'In matching lists at 4 matches.'`. To [choose
particular lines](#choose-which-lines-to-change), supply their numbers.
The count includes the original edit. Use `--json` for the commit, both file
digests, inferred instruction and patch. `--save-session` and
`--replay` work for complete plans. Repeating the inferred
instruction checks stability after applying the patch. At that
point the working diff can contain more than one edit, so it no
longer qualifies to infer a new example.

## Choose which lines to change

The same text can express a different expectation in each function.
This example changes the status after sending a message. A message
still in the queue should keep the old status.

```bash
demo=$(mktemp -d)
git -C "$demo" init -q
cat > "$demo/status.py" <<'PY'
def queued():
    return "pending"

def sent():
    return "pending"

def opened():
    return "pending"
PY
git -C "$demo" add status.py
git -C "$demo" -c user.name=Example -c user.email=example@example.org commit -qm start
sed -i '5s/pending/ready/' "$demo/status.py"
python -m scripts.ocelot_code --root "$demo" --file status.py --repeat-edit || test "$?" -eq 2
python -m scripts.ocelot_code --root "$demo" --file status.py --repeat-edit \
  --instruction 'At lines 5, 8.' --explain
```

The first preview asks about lines 2, 5 and 8. The second suggests
changing just line 8. The developer already changed line 5. In this
case `At 3 matches.` would incorrectly change line 2 too.

Give 2–64 line numbers in increasing order including the example,
separated by commas or spaces. Use this option on its own. It applies
to complete line matches, including any lines already in the desired
state. A nonmatching site stops the entire proposal. A line containing
only punctuation such as `]` does not give enough context to repeat an
edit, even with a count. Recheck the preview after any changes to the
file. See [the 62 additional cases](ocelot-working-check.md#first-results)
for the mistakes that led to this option and the added cost of review.

## Plan before trying the interface

```mermaid
flowchart LR
 A[Pin inputs and tests] --> B[Check one changed line in Rust]
 A --> C[Select single-change controls]
 B --> D[Preview against the working file]
 D --> E[Replay the 55 known examples]
 C --> F[Check unwanted suggestions]
 E --> F
 F --> G[Review the limits and rerun earlier checks]
```

* Leave the editor rules at `55ee2734` unchanged for this comparison.
  Ask for one named, regular UTF-8 Python, JavaScript or Rust file.
  Use the selected commit as the original. Preserve the working line,
  indentation and line endings. Refuse ambiguous diffs, including two
  changed lines. No staging, writes to source, test execution or
  automatic confirmation. Check for stale or invalid input in tests.
* On the 55 opened files replay the actual CLI against an isolated
  working copy containing only the first changed line. Compare every
  remaining proposal to the same request typed out. Apply each patch
  separately, check the original user's line and repeat the explicit
  instruction to verify stability. Check the two previously answered
  questions too. Count the instruction bytes saved, omitting common
  options such as the file name. This measures text, not time.
* As a separate control, what would the same command suggest after
  a file's only change? Use the five histories, order, window and
  exclusions from the [worked line selection](ocelot-worked-edit.md#plan-before-inspecting-cases)
  with these differences. Exclude earlier IDs cited through `ed960919`
  and all 55 paths from the first study within each project. Require
  exactly one removed and one added line in the file. Take up to 25
  separate paths and commits per project. Freeze the selection and
  editor before checking their responses. Report suggestions,
  requests for clarification and unchanged results. An extra line
  disagrees with Git but could still be useful.
* The control is deliberately unlike the intended use, where a
  developer already suspects that more sites need changing. Report
  it separately. It tests the danger of offering changes too broadly
  and gives no credit for finding more real changes.

## Working-file results

The [75 controls](../evaluation/reports/ocelot_transfer_20261227/worked/controls.json)
were fixed in `b3ca4dd9`. They come from Ozagia (23), Ozma (25),
the SDK (9), OzmaOS (16) and Studio (2). The [CLI comparison](../evaluation/repository_coding/transfer/working.py)
used the editor at `0c18978b`. For all 130 files the inferred
instruction, status, reason, revisions and patch matched the typed
request on the same working bytes. The [results](../evaluation/reports/ocelot_transfer_20261227/worked/working.json)
exclude each developer's initial line from the proposed changes.

| Files | Proposals | Additional lines | No matching change needed | Asked for clarification |
| --- | ---: | ---: | ---: | ---: |
| 17 development | 7 | 8 | 1 | 9 |
| 38 opened review | 7 | 14 | 1 | 30 |
| 75 single-change controls | 3 | 6 | 0 | 72 |

In each of the first two groups, five files matched and two proposals
missed changes. One request in each group appeared satisfied even
though Git had other changes. This means the pattern had no remaining
work. It says nothing about other changes in the file. Repeating the
two known scope answers also reproduced both upstream test files.

For the 55 earlier files, `--repeat-edit` replaced `--instruction`
and 7,192 bytes of example text. Both flags are 13 bytes. The file
path, the initial edit and any scope answer are still needed.

Ocelot and repeating the literal line both suggested the same six
extra changes in the controls. They would have altered an unrelated
state table in Ozagia `957fd95a`, two other test timeouts in Ozma
`137c0911` and three more Rust bindings in SDK `b6767056`. Keep this
first observation separate from any refinement.

The [recheck after inspection](../evaluation/reports/ocelot_transfer_20261227/worked/working-guard.json)
kept all 55 earlier responses and both confirmations. All 75 controls
now stop before a patch. In addition to the earlier scope checks,
Ocelot asks for a count on mapping entries and numeric argument
changes and declines changes to declaration mutability. Other ways
of changing arguments and declarations can still be ambiguous.

## A later SDK sample

The SDK advanced seven more changes from `7421a910` to `0c106d4b`.
The other four tips were unchanged. Before reading the subjects or
patches, use the same [subject protocol](ocelot-instruction-cost.md#plan)
with editor `0c18978b`. Preserve the answers before ranking the leads.
Use the prior size and test filters for guided work. Check whether
the selected task admits a worked edit. These seven commits are
separate from the two working-file samples.

The [seven answers](../evaluation/reports/ocelot_transfer_20261227/worked/seven.json)
all requested clarification. The [review](../evaluation/reports/ocelot_transfer_20261227/worked/seven-review.json)
found a changed path among the ten leads in three of six eligible
cases, and a production path in both cases where the parent had one.
The selected SDK change `d8e6a3f4` needs new computed properties. A
single line cannot demonstrate it. The [next experiment](ocelot-loop-summary.md)
used the factory's existing calculations and the public checks.
