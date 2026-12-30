# Learning where to add command arguments

30 December 2026. The [VM exercise](ocelot-insertion-context.md)
asked an instructor for small teaching programs. Can Ocelot learn a
repeated change from two **actual edits** in OzmaOS and transfer it
to ten other files without positions?

## Selection and initial result

At `d1dfd4d0` the graph never received the examples. The practice
reader rejected the source path. Keep the existing graph runtime.
Try the ordinary syntax reader with the
[Bash grammar](https://pypi.org/project/tree-sitter-bash/0.25.1/)
and check what the unmodified graph can learn before changing any rules.
Keep historical corpus selection and automatic writes unchanged.

Use OzmaOS `fdcdb357` against its parent `3884c1a1`. From
`git diff --numstat` take every `scripts/*.sh` with one line removed
and one added. This selects 12 of the 16 shell scripts. The first
two paths in lexical order supply the demonstrations. The instructor
has seen parts of this change, including examples from the other
scripts. The learner gets the other ten original files and no grading
patches. Report every failure, including a failure to parse a file.

[Systematic editing](https://people.cs.vt.edu/nm8247/publications/Meng2011.pdf)
uses examples to infer a transformation.
[GENPAT](https://2019.aseconf.org/details/ase-2019-papers/89/Inferring-Program-Transformations-From-Singular-Examples-via-Big-Code)
uses code context and evidence across files to decide what to keep
fixed. Here the working hypothesis is that the two demonstrations
expose which adjacent words vary. A short repeated flag can occur
on unrelated commands too. Include those cases when testing what the
lesson retains.

## Order of work

1. Expose Bash structure to practice requests. Test unmodified line
   and command lessons, including `command/*` with `--within`.
2. Separate missing structure, unsafe matches and the need for
   approval. Reuse the existing graph terms for any generalisation.
   Check it on unrelated commands and a different grammar.
3. Save the lesson. Measure the original ten files with no explicit
   locations. Report automatic changes separately from questions
   and approvals. Try controls with quoted examples, comments, a
   here-document, a second use, a missing neighbour and an existing
   option. Reapplying the lesson must not duplicate an addition.
4. Compare the proposed bytes with the historical files and run
   syntax checks in isolation. Never run a workload. Do not modify
   the sibling repository.

A score here measures reuse of a demonstrated edit with the target
files named. It cannot establish that a launch succeeds or that
the agent can implement the entire commit.

## Result

The [replay](../evaluation/repository_coding/command_arguments.py)
starts a fresh process for each teaching, recall, approval and
second look. It uses the pinned parent for the ten target files.
Only after the previews does the grader read those ten historical
outputs. The instructor picked the files and reviewed the whole
group. The graph did not choose which programs should use the new
CPU model or invent the option.

| Reading from the same two changes | Before approval | After one approval | Next request |
| --- | --- | --- | --- |
| Ordinary lines | 10 candidates, no patch | 10 edits | No change |
| `--unit command` | 10 candidates, no patch | 10 edits | No change |
| `--unit 'command/*' --within` | 10 candidates, no patch | 10 edits | No change |
| `--within` with automatic unit selection | Asked about `command/*` and `redirected_statement.body/*` | No lesson | Not run |

The three patches are identical. Of 57 commands with `-m`,
the patch changes nine `timeout` commands and one `exec`.
It leaves all 42 `install` and five `realpath` commands alone.
[The recorded grades](../evaluation/reports/ocelot_native_20261229/command-arguments.json)
show **nine byte matches out of ten**. In
`scripts/qemu-secureboot-slots-dev.sh` line 151, Ocelot retained
the original four leading spaces. The historical edit also
removed two. All ten additions agreed and passed `bash -n`
with an empty environment. No shell workload ran.

## How the evidence changed the question

With only a Bash reader, the line lesson wanted to change 36 other
lines in the teaching files and 57 in the targets. The command
lesson found four intended sites with familiar enclosing syntax.
In a similar surrounding statement it would also change an unrelated
`install`. The terminal lesson could not see individual arguments
as complete groups.

The reader now exposes single tokens in repeated grammar fields.
The [graph](../scripts/practice_neighbours.py) checks whether
both adjacent values varied across examples while the next whole
item on either side and the separators stayed fixed. It saw
`-machine`, one varying item, `-m`, one varying item, then `-smp`.
A variable item can occupy several tokens. A match in unfamiliar
surroundings supports a question about an insertion. A reviewed
group applies to that single preview. Changing the files, examples
or proposals invalidates the question.

The [checks](../tests/test_practice_neighbours_migrated.py) also
use a Python list and structured logs with no programming language.
A second copy of the anchor prevents a group offer. Exact spelling
still matters. A separate line can hide an existing option from
the line reader. Prefer a whole command when the command spans
several lines.

An unquoted `echo` with the same arguments still gets a review.
The examples say nothing about its meaning. Where several sites
share a first field the instructor can select that smaller group.
For line lessons, `--keep-line` can protect an example. A partial
match to a protected example needs clarification. Inspect each
proposed use, especially wrappers and quoted shell expansions.

## Try two examples

From Ocelot, use the [practice environment](ocelot-native-learning.md#environment-for-the-history-exercises)
with the Bash parser. These commands create source files for
inspection. Neither script needs to run.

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
git -C "$repo" add show.sh more.sh
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org \
    -c core.hooksPath=/dev/null -c commit.gpgSign=false commit -qm before
sed -i 's/ -f / --fill "$VALUE" -f /' "$repo/show.sh"

python -m scripts.ocelot_code --root "$repo" --file show.sh \
    --learn-edits --save-session "$base/taught"
```

Use the printed lesson ID. Substitute the actual number from
your session for `11`. A pending question returns exit code 2.

```bash
lesson=11
python -m scripts.ocelot_code --root "$repo" --file more.sh \
    --load-session "$base/taught" --recall-edits "$lesson" \
    --save-session "$base/asked"
```

The review shows the pieces that stayed fixed in both examples.

```text
'--from ' [one item] ' -f ' [one item] ' --limit'
```

Review `group-1`. It should list lines 2 and 3, leaving the
`install` on line 1 alone. Use your request ID in place of `16`.

```bash
question=16
python -m scripts.ocelot_code --root "$repo" --file more.sh \
    --load-session "$base/asked" --answer-edit "$question" group-1
git -C "$repo" diff --stat
```

The patch should add `--fill "$VALUE"` before `-f` while keeping
`"$COUNT"` and `$(size -n 3)`. Only `show.sh` should differ on disk.
For a complete command reading, add `--unit 'command/*' --within`
when teaching and `--within` when recalling. Use fresh session names.

To repeat the [OzmaOS exercise](ocelot-integration-review.md#repeat-the-five-checks)
alone with a trusted sibling history, run

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.command_arguments ../ozmaos "$out/args.json" --check
cmp "$out/args.json" evaluation/reports/ocelot_native_20261229/command-arguments.json
```

[Try searching a directory](ocelot-locating-edits.md#try-one-review)
when only the filenames of the examples are known. The wider test
found two scripts where the argument needs a different value.
