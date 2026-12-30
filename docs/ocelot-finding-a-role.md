# Finding the changed field inside a declaration

31 December 2026. [Teach by declaration name](ocelot-teaching-from-history.md)
at `e12e757f` pairs complete declarations. A new difficulty arises
when the same role changes in different surroundings. Replacing
`normalize` with `detox` in a call with one argument and `adjust`
with `scale` in a call with three produced `inconsistent_layout`.
Supplying `call.function` by hand allowed the existing learner to
use both. It asked about a new context when called inside an
assignment. Can the graph discover that role in the history?

## Plan

```mermaid
flowchart TD
 A[Name two changes in complete commits] --> B[Select corresponding declarations]
 B --> C[Observe ranges and parent fields]
 C --> D[Use the instruction to propose changed fields]
 D --> E[Require identical remaining source and a unique role]
 E --> F[Teach the ordinary graph learner and restart]
 F --> G[Try the instruction on a third file]
 G --> H[Check untouched uses, context changes and omissions]
 I[Freeze history selection and grading] --> J[Save the original responses]
 J --> K[Compare on the same development histories]
 H --> K
 K --> L[Freeze the graph and try distinct library histories]
```

The instructor provides both spellings in an example phrase. Vary
the operation, the order of the words and the language. A syntax
role must come from the observations. Reject a second change,
several explanations or an unsupported reading. Never apply a
change while learning the examples.

## Historical comparison

Use the bounded [five-project history](../evaluation/repository_coding/syntax_units.py)
and the existing size, content and path exclusions. Consider Python
and JavaScript source. Enumerate uniquely named top-level functions
with a single changed grammar field. Require the entire remaining
function to match byte for byte. Both spellings must be different
nonempty words of at most 64 bytes and at least one must contain a
letter. Exclude changes to the function's own name. Take at most
one change per commit and one per distinct pair of function bodies
in the fixed history order. Report all choices, including groups
too small to test.

Group by language and role. For each group take the first two
examples in order with distinct old and new words and distinct file
snapshots. Do not fit examples to a particular target. Hold the
remaining changes out, excluding shared commits or parent snapshots.
Record any exposed words. Deliver the original entire file and the
phrase `change OLD into NEW`. Report the first response and a
separate replay with the location. Compare both with changing every
literal occurrence and with leaving the input alone. Score the
requested change in isolation and the entire historical file. Check
for additional edits on completed files. Never run code from these
inputs.

Compare the previous named teaching and automatic discovery on the
same changes. The [sixteen library histories](ocelot-learning-argument-placement.md#additional-library-check)
are reserved until the teaching, graph and grader are committed.
Use the same sampling procedure on their production files. Exclude
revisions and parents already cited at `e12e757f`. The repositories
are familiar and the actual changes might overlap. The teacher
supplies the language by filename, both spellings in order, and the
lesson group. This measures supervised role transfer. It does not
measure independent repair or understanding of the reason for an edit.

## Additional teaching after a compiler refusal

Do not change the first answers. In six library groups an example
did not pass the Python compiler check. Keep the check. For a
separate assisted replay, let the teacher supply the first two
changes from the five development projects in the same role when
available. This replaces two failed teaching groups, `call.function`
and `call.arguments`, covering 45 and nine requests. Keep the
other 44 requests and their original teaching. The teacher knows
the failed groups and the roles. None of the 98 target files or
their changes will be reused for teaching. Use the same scorer and
repeat with the teaching order reversed.

## Using the feature

Pass `--unit auto` with `--from-commit REV NAME`, one `--file` and
a phrase containing both spellings exactly once. The graph asks for
a complete field whose replacement accounts for every changed byte
of the declaration. If one fits it uses that field's parent as the
training unit. Other edits in the file are outside this example.
Omit `--within` here and on recall. Without `--unit auto` the
[original whole declaration lesson](ocelot-teaching-from-history.md)
is still available.

For example, to teach from two real revisions of Ozagia, use the
[history environment](ocelot-native-learning.md#environment-for-the-history-exercises)
and run this from the Ocelot root.

```bash
set -eu
out=$(mktemp -d)
teach=(python -m scripts.ocelot_code --root ../ozagia --learn-edits --unit auto --json --explain)
"${teach[@]}" --file tests/test_markdown_edit.py --from-commit 48c74712 test_four_dashes_do_not_close_frontmatter \
    --describe-edit 'change apply_markdown_edit_script into reviewed_markdown' \
    --save-session "$out/first" > "$out/one.json" || test "$?" -eq 2
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$out/one.json")
"${teach[@]}" --file src/ozagia/harness/structured_output.py --from-commit 2362d44f loads_model_json \
    --describe-edit 'change json.loads into _loads_strict_json' \
    --load-session "$out/first" --lesson "$lesson" --save-session "$out/both"
```

The [rule](../scripts/practice_units.py) uses named children and
their roles in the grammar. It requires equal offsets to the left,
identical prefixes and suffixes and the same parent boundaries
relative to the surrounding declaration. More than one matching
role stops the lesson. The example with the second function moved
from line 58 to 92. Neither import names nor the dotted path
were supplied as grammar facts. The source reader compares the
selected byte ranges with their measured digests before learning.

The [tests](../tests/test_practice_history_migrated.py) reverse the
phrase to `use NEW over OLD`. Both Python and JavaScript transfer
a call change across functions of different lengths and with
different argument counts. In a separate Bash check, unequal
numbers of command arguments made the enclosing records too
different for the current learner. Additional whitespace changes,
another edit, repeated words or two eligible roles can all stop
the new field selection. The limits are 8,192 named fields per
reading, two MiB of measured ranges and 64 phrase matches per side.

## First results

All measurements compare bytes without executing historical code.
`directed` gives both spellings. `located` also gives the line and
byte column of the original instructor's selected unit. The whole
declaration condition uses the function's start. The field condition
uses its parent's start. The reports retain the word's start too.
The [first selection](../evaluation/reports/ocelot_native_20261229/role-history/five-selection.json)
was repeated after recording the extra addresses. Removing those
addresses gave the original selection byte for byte on reserialization.

The five-project walk admitted 13 changes in eight roles. Only
`call.function` left cases after two examples. The
[whole declarations](../evaluation/reports/ocelot_native_20261229/role-history/five-whole.json)
did not teach a relation. The [initial field request](../evaluation/reports/ocelot_native_20261229/role-history/five-auto.json)
also failed. A graph record compared unequal after transport, even
though the selected ranges and their hashes agreed. Checking those
identities directly allowed [both examples](../evaluation/reports/ocelot_native_20261229/role-history/five-fields.json)
to teach the same role. The SDK request at `9f58f603` required an
address. The Ozma request at `621a2768` encountered a
[nested call](ocelot-changing-nested-calls.md). Reversing the
examples gave the same decisions.

### Separate library run

The [selection](../evaluation/reports/ocelot_native_20261229/role-history/library-selection.json)
at `cb9470ff` considered 12,340 file pairs from sixteen libraries.
139 declarations qualified across 26 roles. Eleven groups left
requests to try after teaching and overlap exclusions. Grades
require exact bytes, including the unchanged rest of the file in
the isolated edit condition. An exact isolated change can still
leave unrelated work undone. A different patch receives no credit.

| Teaching or operation | Requests | Exact isolated edits | Different edits | Withheld | Complete files |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Whole declarations](../evaluation/reports/ocelot_native_20261229/role-history/library-whole-grade.json) | 98 | 0 | 0 | 98 | 0 |
| [Field from examples](../evaluation/reports/ocelot_native_20261229/role-history/library-fields-grade.json) | 98 | 5 | 1 | 92 | 0 |
| Same lesson with a site | 98 | 7 | 0 | 91 | 0 |
| Literal global replacement | 98 | 38 | 60 | 0 | 22 |
| No edit | 98 | 0 | 0 | 98 | 0 |

In the [first responses](../evaluation/reports/ocelot_native_20261229/role-history/library-fields.json)
each exact addressed case had two words absent from that group’s teaching. Five changed
the type of a parameter, one changed a function's return type and
one changed the iterable in a comprehension. The [reverse run](../evaluation/reports/ocelot_native_20261229/role-history/library-fields-reverse-grade.json)
gave the same outcomes. No completed file received a repeat edit.

In the one different unlocated preview, Pydash `e6110916` changed
two similar expressions. The grader reserved the one in `camel_case`.
Ocelot proposed the one in `separator_case` and asked about
`camel_case` because its surrounding statement differed. Both were
in the original change. This partial answer earns zero.

Of eleven groups, six could not supply Python symbol tables. Five
first examples contained Python 2 print statements inside the chosen
declaration. In the sixth, a different part of the source failed to
parse. Neither version runs examples with missing compiler facts.

### Second teacher

At `7fa09b99` I gave the learner the two available pairs from
Ozagia in place of examples the compiler could not read. Four
other groups still had no usable examples. The original files,
instructions, grader and 98 requests stayed fixed. This is an
assisted replay after observing the failed lessons.

| [Result](../evaluation/reports/ocelot_native_20261229/role-history/library-supplement-grade.json) | Exact isolated edits | Different edits | Withheld | Complete files |
| --- | ---: | ---: | ---: | ---: |
| Both spellings | 21 | 1 | 76 | 2 |
| Both spellings and a site | 40 | 0 | 58 | 7 |

Of the 33 newly exact addressed edits, 29 changed the called
function and four changed its arguments. Both words were new in
38 of 40 exact addressed edits and all 21 unlocated successes.
The [responses](../evaluation/reports/ocelot_native_20261229/role-history/library-supplement.json)
were unchanged on [reversal](../evaluation/reports/ocelot_native_20261229/role-history/library-supplement-reverse-grade.json).
No repeat changed a completed file. Neither the field comparison
nor matching a complete file measures whether a program works.

## Reproduce

Use the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises)
at `7fa09b99` with the [five sibling checkouts](../evaluation/repository_coding/mixed_history.py)
under `..`. Set `LIB` to a directory with the sixteen bare
[repositories](../evaluation/repository_coding/transfer/keyword_libraries.py)
at their pinned histories. Keep `words.json` local. The public
selection records hashes of the words. The failed early `five-auto`
attempt predates the corrected field comparison.

```bash
set -eu
out=$(mktemp -d)
study=evaluation.repository_coding.transfer.role_history
python -m "$study" .. "$out/five"
python -m "$study" "$LIB" "$out/libs" --libraries
measure_edits() {
    local source=$1 folder=$2 label=$3
    shift 3
    python -m "$study" "$source" "$folder" --run "$label" "$@"
    python -m "$study" "$source" "$folder" --grade "$label"
}
for group in five libs; do
    root=..
    if [ "$group" = libs ]; then root=$LIB; fi
    measure_edits "$root" "$out/$group" whole
    measure_edits "$root" "$out/$group" fields --auto
    measure_edits "$root" "$out/$group" fields-reverse --auto --reverse
done
measure_edits "$LIB" "$out/libs" supplement --auto --teachers .. "$out/five"
measure_edits "$LIB" "$out/libs" supplement-reverse --auto --teachers .. "$out/five" --reverse
```
