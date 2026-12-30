# Can a saved lesson work inside another language?

30 December 2026. Start at `ffc7529b`. Two launch scripts
in [the wider directory](ocelot-locating-edits.md) need a
variable where the demonstrations use an inline expression.
A third needs a report field but no change to its launch. Part
of the work is in Python stored inside Bash. A source reader
that sees only shell commands should leave the Python alone.

[Tree-sitter](https://tree-sitter.github.io/tree-sitter/3-syntax-highlighting.html#language-injection)
describes parsing part of a syntax tree with another grammar.
[IntelliJ](https://plugins.jetbrains.com/docs/intellij/language-injection.html)
binds an embedded fragment to its host. [Bash](https://man7.org/linux/man-pages/man1/bash.1.html)
can expand a here document or remove tabs. Take literal bodies
only. Leave identifying the body and its language to the instructor.

## Plan

```mermaid
flowchart LR
 A[Teach a change in ordinary source] --> B[Save and reload]
 B --> C[Try the whole shell file]
 B --> D[Try a separate copy of its Python]
 C --> E[Read the literal section in place]
 D --> E
 E --> F[Use the original lesson and review its proposal]
 F --> G[Reparse both languages and verify the surrounding bytes]
 G --> H[Grade the complete file and each change]
 G --> I[Change just the teaching and repeat in another language]
```

* Use the parent of OzmaOS `fdcdb357`. The instructor has read
  both versions. First try the `cpu_model` field in
  `scripts/qemu-ozmad-guest-manager-smoke.sh`. Compare a lesson
  on two standalone dictionaries with the same lesson on a
  detached Python file and the full script. Keep the first
  response, including any failure.
* Then try `scripts/qemu-dev-initramfs-smoke.sh`. This is one
  of the two exceptions. The instructor may teach the six changes
  in order, including the name, default, argument position and
  report fields. Count demonstrations, locations, questions and
  complete historical bytes. Preserve every first result and
  report any extra help.
* Use the same graph, operations, saved examples and checks as for
  ordinary files. Read the literal section as an observation.
  Do not select a target, infer an edit or supply any project
  names in the reader. Keep proposals tied to the entire file.
  Refuse ambiguous boundaries and attempts to change a delimiter.
  Check a second inner grammar, a changed host, malformed input,
  another lesson and a second application.
* Use temporary copies, `git apply`, syntax checks and
  independent observations of the requested fields. No execution
  of a script, embedded code, emulator or historical checker.
  Record which errors syntax would have missed. These are
  supervised examples on already inspected code.

## First results

Two small Python files show an insertion after the last pair in
a dictionary inside a report. The examples vary an earlier value.
Give the graph `--within` and `--unit 'dictionary/*'`. At
`ffc7529b`, Bash has no such unit. A separate copy of the
Python yields **no proposal** either. The lesson retains the
outer pair and its contents, including the wrong number of
fields for the new file.

Selecting just the value with `--unit 'pair.value/*'` reveals
a second problem. The dictionary has a trailing comma. Reading
the unchanged prefix consumed the comma, and the graph could
no longer identify the last complete child. It returned
`need_complete_sequence`.

At `a3a0dd0a` the graph can compare the endings first if the
ordinary reading fails. In this case two different records
agree on the last child, the insertion and all the characters
after it. Require the same ending and one possible location.
Moving the same item into the middle or withdrawing the only
demonstration with a different prefix blocks the proposal. The
[tests](../tests/test_practice_context_migrated.py) also cover manifests, lists and
JavaScript objects.

The same two examples, now using `pair.value/*`, identify one
dictionary in the detached Python. After confirmation all bytes
match and the lesson has no second proposal. The [reader](../domains/code_practice.py)
at `461c8407` can make that observation in the original script.
The first local draft used the section name as a file key and
failed to resolve the path. After correcting the address we got
the same location, at line 81 of the script instead of line 32
of a detached file. Confirming it reproduced the entire script.

For the second script we taught three Bash and three Python
lessons with two small examples each. On the original input all
six found the intended location. A lesson for passing the new
argument found a second location too. Both commands include
`"$CPUS"`. **Neither syntax alone nor an address identifies the
correct meaning.** Asking for the launch change by its position
left an unanswered question about context. Skipping this step
and accepting the first of the two offers for passing an argument
puts a bare `"$CPU_MODEL"` on the wrong command. The second offer
leaves only the launch change undone.

Answering the launch question with the displayed group instead
made that change. Asking for the next step now identified only
one command. The other already had the new argument. Five location
confirmations and that group approval reproduced the complete
historical file. The instructor gave the order, both languages,
the delimiter and the additions in full.

## Can checks replace the six location decisions?

```mermaid
flowchart LR
 A[Same twelve examples and six lessons] --> B[Supply the order and six checks]
 B --> C[Try the ordinary sequence on the whole script]
 B --> D[Declare one section and its language for the file]
 D --> E[Graph compares the observed roles with each available grammar]
 E --> F[Check alternatives on the whole script]
 F --> G[Inspect one complete preview]
 F --> H[Withhold on disagreement or a missing effect]
 G --> I[Learn a phrase on smaller scripts and retry after restart]
```

Start at `461c8407`. Check the assignment, invocation, additional
Python argument, matching index, recorded argument list and report
field. These are strong instructor-supplied checks. Inspect
independent omissions and report how many of them still parse.
Use the world adapter with a trusted text observer. Keep scripts
out of the Python test runner. No sibling code is executed.
Try a different marker, another inner language, a change of
evidence during measurement and a file missing a required edit
site. Do not infer the language of a body from its spelling.

## Sequence results

The [script exercise](../evaluation/repository_coding/literal_report.py)
uses the two historical filenames and six pairs of small
demonstrations. At `461c8407` requesting the six steps with checks
stopped at the second step. A command with redirected output was
outside the scope of the two examples. Adding `>out` to both
demonstrations of that step got through all three shell changes.
The reader then tried to look for a Python module in Bash.

At `a29820b5` the [graph](../scripts/practice_sequences.py)
compares the field types on **both** sides of each demonstration
with the grammars offered by the source reader. If any step has
more or less than one matching reading, the graph asks for
clarification before the first measurement. A shell edit can
move the section while preserving its contents. An edit inside
the section must preserve all the surrounding bytes. Every check
receives the whole script.

| Offer | Runs of the checks | Result |
| --- | ---: | --- |
| Original lessons and both readings | 3 | No patch. The launch examples lack the redirection. |
| Two revised examples, six steps and both readings | 13 | Exact script. No supplied positions. |
| Teach `record the chosen cpu model` on two smaller scripts | 13 + 13 | The first asked for more evidence. The second supported the phrase. |
| Same phrase on the historical parent, no section | 0 | Stopped before any change. |
| Phrase, section and checks after restart | 13 | Exact script again. No step list or positions. |
| Ask again on the result | 1 | No change. |

The two smaller scripts mark the Python with `INFO` and `RECORD`.
The actual script uses `PY`. The instructor identifies that section,
its grammar and the expected effects. Ordinarily each step measures
the current file and the candidate, then the last run confirms
the complete preview. There is no estimate of development time saved.

Every single omission still passes both syntax checks. The six
observations each caught one omission. **All six accepted a
different mistake.** Teaching `-cpu $CPU_MODEL` without the quotes
led to an unquoted launch argument after 15 measurements. The
argument reader discarded quotes. A seventh check inspects the
original tokens. With that check the same bad lesson stops after
four measurements without returning a patch. The reported replays
use all seven checks except for that comparison.

These are structural observations for the given fixtures. No
script, emulator or Python fragment ran. Launching the VM correctly,
handling unexpected environment values and satisfying a wider
contract are open questions. The [record](../evaluation/reports/ocelot_native_20261229/literal-report.json)
also includes the placements from the manual run.

## Try a literal body

Use the [practice environment](ocelot-native-learning.md#environment-for-the-history-exercises)
from Ocelot. These commands edit two separate Python files in a
temporary repository. The Bash file contains two similar lists.

```bash
base=$(mktemp -d)
repo="$base/demo"
git init -q "$repo"
printf "items = ['east', 'tail',]\n" >"$repo/a.py"
printf "items = ['west', 'tail',]\n" >"$repo/b.py"
cat >"$repo/run.sh" <<'EOF'
cat <<'NOTE'
items = ['note', 'tail',]
NOTE
python3 - <<'PART'
items = ['north', 'tail',]
PART
EOF
git -C "$repo" add a.py b.py run.sh
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org \
    -c core.hooksPath=/dev/null -c commit.gpgSign=false commit -qm before
sed -i "s/'tail',/'tail', 'receipt',/" "$repo/"{a,b}.py

python -m scripts.ocelot_code --root "$repo" --file a.py --file b.py \
    --learn-edits --unit 'list/*' --within --save-session "$base/taught"
```

Use the printed lesson number in place of `11`. The first request
below asks about line 5, byte column 9 and exits with code 2.
Check the displayed location before the next command.

```bash
lesson=11
args=(--root "$repo" --file run.sh --heredoc PART python
      --load-session "$base/taught" --recall-edits "$lesson" --within)
python -m scripts.ocelot_code "${args[@]}"
python -m scripts.ocelot_code "${args[@]}" --target-site 5:9
git -C "$repo" diff --stat
```

The preview should add `'receipt'` to the list in `PART`, leaving
`NOTE` alone. Only the two demonstrations should differ on disk.
This reader requires exactly one literal here document with the
specified simple, quoted delimiter per file. Use a plain `<<`,
a newline after the delimiter, and ordinary lines or an explicit
syntax unit. An answer to a saved question reuses the section
and rechecks the full script.

For a sequence use `world.preview_edit_sequence` or
`world.preview_taught_edits` with `heredoc=("PY", "python")`
and a trusted `checker(path, source)`. See `measured` in the exercise.
The CLI's `--test-edits` still requires Python source files.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.literal_report ../ozmaos "$out/report.json" --check
cmp "$out/report.json" evaluation/reports/ocelot_native_20261229/literal-report.json
```
