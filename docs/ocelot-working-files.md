# Learning across working files

29 December 2026. Begin at `e62e8bce`. The [context exercise](ocelot-context-answers.md)
required a new recall for every path. A human usually sees one group
of related files. Can the same graph ask about a use in one of those
files, incorporate the answer after restart and prepare one reviewable
patch for the group?

```mermaid
flowchart LR
    A[Parse each file separately] --> B[Present one ordered set of observations]
    B --> C[Learn from selected examples]
    C --> D[Check each unedited site]
    D --> E[Ask where contexts differ]
    E --> F[Reload and verify every input]
    F --> G[Record one example at the original site]
    G --> D
    D --> H[Validate each file independently]
    H --> I[Show a single patch]
```

* Use the existing source reader and the same single graph request.
  Preserve per-file indentation, neighbours, line endings, grammar and
  local position. Keep lesson identity stable between one-file and
  several-file requests. Reject additions, omissions, reordered paths,
  changes to any source and incomplete or conflicting evidence when
  answering. A file cannot supply a missing boundary of another file.
* Allow explicit teaching and target sites and exclusions. Test
  unchanged inputs, conflicting answers, several occurrences per
  line, empty files, different path lengths and restarts. Applying
  the preview stays outside the learner.
* On the inspected other-file study concatenate only observations,
  never file contents. Use groups of up to 16 paths in the recorded
  order. Compare proposals to the individual ones before teaching.
  For the four context lessons, load the same initial examples,
  answer one displayed question if possible and verify the previews
  with Git. Report costs and any effect on the controls. Keep the
  instructed occurrence and its file outside the transfer score.

## Ask about two other files

From the Ocelot checkout run these Bash commands with the
[practice dependencies](ocelot-coding-ability.md#learn-from-a-working-edit).
The first two files contain a call inside a function. The last two
make the same call at module level. One uses CRLF and the other has
no final newline. The instructor wants the same substitution in
both contexts.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
for name in a b
do
    printf 'def do_work():\n    tick()\n' > "$repo/$name.py"
done
printf 'tick()\r\n' > "$repo/c.py"
printf 'tick()' > "$repo/d.py"
git -C "$repo" add .
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm before
for name in a b
do
    printf 'def do_work():\n    run()\n' > "$repo/$name.py"
done
files=(--root "$repo" --file a.py --file b.py --file c.py --file d.py)
python -m scripts.ocelot_code "${files[@]}" --learn-edits --save-session "$work/question" \
  --explain --json > "$work/first.json" || test "$?" -eq 2
request=$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' < "$work/first.json")
python -m scripts.ocelot_code "${files[@]}" --load-session "$work/question" \
  --answer-edit "$request" use --save-session "$work/answered" > "$work/review.diff"
git -C "$repo" apply --check "$work/review.diff"
cat "$work/review.diff"
```

Expect one question at `c.py:1`, then a patch changing just `c.py`
and `d.py`. Inspect it before applying it. The CLI does not write to
the source files. Load the same original question and choose `keep`
to try the opposite answer. Use a different save path.

### Addresses and limits

Pass up to 64 distinct `--file` arguments or [one Git glob](ocelot-locating-edits.md#try-one-review)
with `--tracked`. Test-backed edits allow 16 files. For more than one path use
`--teach-site a.py:2`, `--target-site c.py:1:1` or `--keep-line d.py:1`
to address a teaching example, target or counterexample. The optional
last number is a one-based UTF-8 byte column. Give all the original
files, in order, to answer. Every source must still match. The same
rule applies to files without selected targets. The `files` array in
a joint JSON response has a path and two digests per file. Given
and changed lines include the path. The single-file format is
unchanged. Use `WorldAdapter.preview_working_files` and
`WorldAdapter.answer_working_files` for an ordered mapping of paths
to source text.

## Results

In the first comparison, two separate context questions in OzmaOS
`9e7995d6` each covered one site. The graph put a missing role ahead
of a new role, so the existing answer was for a different file.
The comparison stopped. In four non-code trials the same rule twice
favoured a later or less useful question. At `0c6920a7` the graph asks
about the most sites first, then prefers the earliest observation in
the supplied order. All four trials passed on replay.

In the [recorded comparison](../evaluation/reports/ocelot_native_20261229/working-files.json)
one teaching file still failed to parse. The other 782 previews
required 140 requests, 80 of them for multiple files. The graph
showed seven questions across these requests, down from 18.
All 782 results matched the earlier individual previews by digest
after applying patches in disposable directories.

The same four [review decisions](ocelot-context-answers.md) changed
11 results on other files. All 31 files in that comparison matched
the reviewed individual results. This reduces the number of requests
needed for the same answers. We did not measure human time savings
or new ticket success. To repeat after the context study, use the
original inputs, individual previews and matching answers.

```bash
python -m evaluation.repository_coding.working_files "$inputs" "$other" "$out/matching" "$out/joint.json"
```
