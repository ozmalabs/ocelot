# Can a lesson locate its own files?

30 December 2026, starting at `1dd1871d`. In the
[argument exercise](ocelot-command-arguments.md) the instructor
already knew all ten remaining filenames. A developer who just
edited two files often wants to know where else the same change fits.

[LASE](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/lase-icse-2013.pdf)
separates finding locations from making edits. The December
[Compose preprint](https://arxiv.org/abs/2612.06202) describes
reviewing recurring changes as groups. Keep those two distinctions
in the measurement. Discovery means identifying files in an explicit
scope from evidence in the current lesson. It does not imply that
a project wants the change everywhere.

## Plan

```mermaid
flowchart LR
 A[Take the same two actual edits] --> B[Show all tracked scripts]
 B --> C[Measure the existing limit and two smaller requests]
 C --> D[Review the complete scope after one restart]
 D --> E[Check filenames, changed lines and complete bytes separately]
 D --> F[Change a file or the scope before approval]
 E --> G[Repeat on different source with a different lesson]
 F --> G
```

* Take every tracked `scripts/*.sh` in OzmaOS at `3884c1a1`.
  There are 23. Apply only the original two demonstrations from
  `fdcdb357`. Include both of those scripts in the search.
  There are ten previously graded files, four other changed scripts
  with larger or different edits and seven that did not change.
  This is a follow-up on inspected history.
* The primary reading is `command/*` with `--within`. First try giving
  all the names to the unchanged CLI. Also use consecutive groups
  of at most 16 names in Git order. Record parse failures and
  every candidate. Count automatic proposals, approved edits and
  changes to untouched scripts separately.
* Give the instructor one choice of the complete displayed group.
  Preserve the response before reading the other historical bodies.
  Report whether a proposed line appears in the historical change
  and whether the complete output matches. Allow for leading spaces
  only in the line comparison. Check syntax without executing a
  script. Repeat the request on the results.
* Use the graph for matching and grouping. Keep source enumeration,
  validation and text rendering at the boundary. Check the original
  approvals against changed inputs, including files with no proposal.
  Do not write to any sibling repository.

## First result on the directory

With `692dc9dd`, giving the CLI all 23 filenames failed at its
16-file limit. Two consecutive batches produced groups of seven
and five sites. No automatic edits. The instructor approved both
complete groups in disposable copies before grading.

| Remaining files | Result of approving every candidate |
| --- | --- |
| 10 with a single replacement | Nine exact files and one indentation difference. |
| 4 with larger or different changes | Two different insertions and two files with no proposal. |
| 7 untouched files | No changes. |

The two extra proposals are **wrong for this commit**. Although the
location is right, both scripts use `"$CPU_MODEL"`. The demonstrations
taught an inline default. The actual scripts also need changes beyond
the command. We inspected these differences after saving the previews.

Using the line lesson and marking those two rows with `--keep-line`
also blocked four intended insertions in the first batch. An
exception to a single group review need not become permanent
evidence about similar lines in future files.

## Result on all 23 scripts

The [same exercise](../evaluation/repository_coding/command_arguments.py)
now gives the graph one complete directory with `--tracked 'scripts/*.sh'`.
The first group covers twelve sites and the alternatives cover four
and eleven. No patch appears before review. Accepting all twelve
gives the same results as the two batches above. This includes the
**two wrong arguments**.

After inspecting those cases the reviewer left out the two sites
with `--omit-site`. The resulting patch is byte for byte the one
produced by [naming ten files](ocelot-command-arguments.md#result)
beforehand. Applying it to a disposable copy and asking again
shows just the two omitted sites. The graph still considers them
plausible. A one-time answer gives it no reason to distinguish
the two kinds of script. Teaching and searching in the same
request also gives the same question and patch.

The [record](../evaluation/reports/ocelot_native_20261229/command-arguments.json) includes both readings.
No scripts were executed. An argument can parse and still be
wrong for the caller. We have no timing comparison with a
developer doing this unaided.

## Try one review

In an [environment with the Bash reader](ocelot-native-learning.md#environment-for-the-history-exercises),
run the following from Ocelot. This makes a separate Git repository,
changes two calls in one file and asks where else the change fits.

```bash
base=$(mktemp -d)
repo="$base/work"
git init -q "$repo"
cat >"$repo/show.sh" <<'EOF'
run --from east -f 20 --limit 7
run "$TOOL" --from west -f 30 --limit 9
EOF
cat >"$repo/more.sh" <<'EOF'
install -f source dest
run "$APP" --from north -f "$COUNT" --limit 4
run --from 'east wing' -f $(size -n 3) --limit 5
EOF
printf 'run --from west -f 12 --limit 3\n' >"$repo/display.sh"
git -C "$repo" add show.sh more.sh display.sh
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org \
    -c core.hooksPath=/dev/null -c commit.gpgSign=false commit -qm before
sed -i 's/ -f / --fill "$VALUE" -f /' "$repo/show.sh"

python -m scripts.ocelot_code --root "$repo" --tracked '*.sh' \
    --unit 'command/*' --within --learn-edits --save-session "$base/asked"
```

The pending question returns exit code 2. Check that the first
group covers `display.sh:1`, `more.sh:2` and `more.sh:3`. Suppose
the display should keep the shorter command. Use the printed
request number in place of `14`.

```bash
question=14
python -m scripts.ocelot_code --root "$repo" --tracked '*.sh' \
    --load-session "$base/asked" --answer-edit "$question" group-1 \
    --omit-site display.sh:1
git -C "$repo" diff --stat
```

The preview should change the two calls in `more.sh`. Only
`show.sh` should differ on disk. In this example a second group
selects the same two locations directly.

* Quote the Git glob. `*` stays in one directory. Use `**/` for
  nested directories. The index supplies the names and the
  working tree supplies the text. Untracked files stay out.
* The scope can contain 1 to 64 regular files, each at most
  256 KiB. The 4 MiB total applies separately to the original
  and current files. Test-backed previews still allow 16 files.
* Use the same files when answering. Edits even to a file
  without a suggestion can change the question. Review again
  if the set of files or their contents changes.
* To narrow an offered group, repeat `--omit-site PATH:LINE`
  as needed. Use `PATH:LINE:COLUMN` for two sites on one line.
  Choose distinct members of that group and keep at least one.
  Rename groups must stay together. The saved question must
  offer this option. An answer consumes the question in the
  updated session. Restoring an earlier copy restores its state.

[Two more scripts](ocelot-embedded-source.md#first-results)
needed new examples and a view of the Python code in their here
documents. One was among the two omissions. In the other the
original lesson had no argument to add.
