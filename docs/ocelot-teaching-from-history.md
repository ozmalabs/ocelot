# Teaching directly from a commit

31 December 2026. The [two-function exercise](ocelot-learning-from-whole-functions.md)
uses a script to cut functions out of the history. A developer already
knows the file, a name and what the edit means. Can those three
observations and a commit ID replace the extraction script?

## Baseline at `ec5eb986`

A teacher supplied both full versions of the file, the phrase,
`function_definition/*`, `--within` and the line at which the chosen
function starts. The worker change had three functions on each side.
The graph asked for a second instruction after seeing line 17. At
`f69c6db6` the teacher identified `investigate` at line 83. The file
went from seven outer functions to nine. The adapter stopped with
`preserve the number of syntax units` before the graph could use the
example.

## Plan

```mermaid
flowchart TD
 A[Read both blobs at a single parent commit and its child] --> B[Observe names and ranges in both complete trees]
 B --> C[Graph checks identity, scope, kind and change]
 C --> D[Refuse missing, unchanged or ambiguous examples]
 C --> E[Read the selected ranges in their original context]
 E --> F[Use ordinary instruction learning and save the evidence]
 F --> G[Restart between examples and before a fresh request]
 G --> H[Compare with the earlier explicit and tested previews]
 G --> I[Repeat with a different language and change]
```

The teacher names one declaration. Neither the line nor the grammar
name should be necessary. Do not infer a rename, accept ambiguous
spellings, teach unrelated changes, run project code or change the
checkout. Preserve the strict checks on ordinary working edits.
Measure the result at the same new printing request. Keep the target
worker's second change out of the lesson.

## Use a commit as an example

With the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises)
and both Ozagia commits available locally, run this from the Ocelot
root. The [complete demo](../evaluation/repository_coding/history_demo.sh)
runs the same two commands followed by the new request.

```bash
set -eu
work=$(mktemp -d)
teach=(python -m scripts.ocelot_code --root ../ozagia --learn-edits --json --explain)
"${teach[@]}" --from-commit c9107397 dispatch_once --file src/ozagia/core/outcomes/worker.py \
    --describe-edit 'pass baseline_ref' --save-session "$work/first" > "$work/one.json" || test "$?" -eq 2
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/one.json")
"${teach[@]}" --from-commit f69c6db6 investigate --file src/ozagia/integrations/ozma/ocelot.py \
    --describe-edit 'pass sources' --load-session "$work/first" --lesson "$lesson" \
    --save-session "$work/learned" > "$work/two.json"
```

The first command asks for a second example and returns 2. Check the
reported pattern before continuing with a new lesson. After both
examples the reported pattern should be `supported`. Use
`--load-session "$work/learned"` with `--ask-edit 'pass indent' --within`
on a new file. Confirm the intended function using `--target-site`.
For an exercise that also verifies the change run

```bash
bash evaluation/repository_coding/history_demo.sh ../ozagia
```

### What it learns

`--from-commit REV NAME` uses one `--file` and `--describe-edit`.
Use `HEAD` or a hexadecimal commit ID. The [reader](../domains/repository_snapshot.py)
resolves the ID once. It requires one available parent and a regular
file at the same path on both sides. Teaching does not execute the
file, consume uncommitted edits, offer a patch or require a checkout
of that commit. The JSON `example` field records both full file hashes,
the commit IDs and the graph's decision. The top-level `before`
and `after` hashes still describe the unchanged preview.

The [graph](../scripts/practice_units.py) compares named syntax ranges
independently on both sides. It requires one occurrence of the
requested name per side, both at file scope, with the same spelling,
same grammar kind and different content. It counts normalized Python
spellings together. Any other matching name field, including a nested
one, can prevent the selection. This is conservative. A declaration
in an [unchanged export](ocelot-typed-source-edits.md#teaching-from-an-export)
can also count as file scope. Decorators, overloads, renames,
import resolution and moves to another file remain outside this exercise.

The [source reader](../domains/code_practice.py) checks both selected
byte ranges against the graph's recorded digests before submitting a
single example to normal instruction learning. The learner still
has to explain the complete change in that declaration. A selected
range can produce an unsupported lesson. Other declarations in the
same commit never become additional examples or edit targets here.
Save questions and lesson IDs together. Use trusted local sessions.

## Measured results

At `f2713889` both full revisions worked. The graph chose the function
on line 17 in the first file and the one on line 83 in the second.
The [recorded run](../evaluation/reports/ocelot_native_20261229/argument-placement/functions-whole.json)
and [reverse run](../evaluation/reports/ocelot_native_20261229/argument-placement/functions-whole-reverse.json)
preserved the complete earlier printing and worker results. Each
test-selected answer took six suite runs. The worker still received
the inner edit as part of its input. These runs removed the manual
extraction step and retained the original guidance and limitations.

To regenerate both records, run

```bash
out=$(mktemp -d)
exercise=evaluation.repository_coding.transfer.keyword_functions
python -m "$exercise" ../ozagia "$out/functions-whole.json" --history
python -m "$exercise" ../ozagia "$out/functions-whole-reverse.json" --history --reverse
```

The [controls](../tests/test_practice_history_migrated.py) also use
Python, Bash and JavaScript histories. In each the declaration
moved past other changes, the working copy could not parse, and the
saved lesson changed the named call in a third function. Separate
tests check ambiguity, mixed scopes, unchanged content, missing paths,
merges, missing parents and rejected inputs. Ordinary working examples
retain the original alignment requirement.
