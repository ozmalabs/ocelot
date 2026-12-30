# Naming the declaration that should change

31 December 2026. In the [field comparison](ocelot-finding-a-role.md)
the assisted learner recovered 21 isolated edits with both words and
40 with both words and a line and byte column. A declaration name is
easier to give and can survive line movement. The graph already
learns [enclosing words](ocelot-learning-instructions.md#what-the-graph-learns).
Can it learn how to use them with full commits and automatic field selection?

## Plan

```mermaid
flowchart TD
 A[Freeze a new instruction on the same files] --> B[Use existing enclosing words with no code changes]
 B --> C[Compare two spellings, a declaration name and a byte location]
 C --> D[Inspect stopped and partial previews]
 D --> E[Check which cases actually need new knowledge]
 E --> F[Try repeated names, changed nesting and conflicting contexts]
 F --> G[Repeat on another language and after a restart]
 G --> H[Replay the comparison and account for regressions]
```

Start at `38290e55`. For each demonstration and each request use
`in NAME change OLD into NEW`, with the same names already supplied
to teach from Git. Give the target name from the selected historical
declaration. Keep the original selection, grading, order control,
incompatible compiler checks and second teacher policy. A name is
additional guidance. Do not infer developer time savings or
independent task success. Preserve the original answers. Keep a
separate explicit location requirement for removal of a nested call.

## First answers

On both teaching orders, the [first named attempt](../evaluation/reports/ocelot_native_20261229/role-history/five-named.json)
gave no exact answer on the two sibling requests. The SDK
instruction `in attempt_leaf_reader change ValueError into _AttemptBudget`
changed a budget check at line 29. The historical change at line
79 belongs inside `fetch`, which is inside `read`, which is inside
`attempt_leaf_reader`. The old rule recognized only the nearest
subject. Giving the outer name and an exact location together
excluded the desired change. Repeating the name on the historical
result also changed the wrong check.

On the [same library requests](../evaluation/reports/ocelot_native_20261229/role-history/library-named-grade.json),
39 of 98 first attempts were exact isolated changes, six matched
whole files and no other patch was issued. This used the two
additional lessons from the [second teacher](ocelot-finding-a-role.md#second-teacher).
With locations the scores were 40 and seven respectively. The
[reverse comparison](../evaluation/reports/ocelot_native_20261229/role-history/library-named-reverse-grade.json)
gave identical outcomes.

One **repeat** was wrong. In Packaging `82ca37d9`, the words
`in sys_tags change () into (warn=warn)` originally left two
possible sites. In the completed function, `generic_tags` had
received the argument. The prior learner redirected the same
words to `interpreter_name`, the one remaining empty call. A check
for existing results had excluded instructions with a name.

## Name the narrower scope

The [graph](../scripts/practice_units.py) can now associate a varying
word with a named declaration that encloses an edit. The syntax
reader supplies all enclosing names and kinds with a named body.
It keeps these facts separate from Python's compiler bindings.
The word must identify one stable owner on both sides of each
example and its position and kind must agree across examples.

On recall there can be several relevant enclosing names.
An unlocated use under a further declaration requires a choice,
even if it is the only one left. Another occurrence of the requested
result inside the same scope can also explain the request. Ocelot
then asks about the remaining site. Review `questions` and
`possible_results`. A more specific instruction can resolve the
question, as can a matching explicit location. Neither overrides
an absent declaration.

For example, use the [teaching commands](ocelot-finding-a-role.md#using-the-feature)
with the two descriptions below in the same order. Keep the names
in the instructions as well as the `--from-commit` arguments.

```text
in test_four_dashes_do_not_close_frontmatter change apply_markdown_edit_script into reviewed_markdown
in loads_model_json change json.loads into _loads_strict_json
```

After the two lessons the following reads the earlier SDK version
in a new directory. In the first request review all seven locations.
The second should produce a single change.

```bash
path=python/ozma_sdk/ozmapack_attempt_reader.py
mkdir -p "$out/target/$(dirname "$path")"
git -C ../ozma-sdk show "9f58f603^:$path" > "$out/target/$path"
ask=(python -m scripts.ocelot_code --root "$out/target" --file "$path" --load-session "$out/both" --explain)
"${ask[@]}" --ask-edit 'in attempt_leaf_reader change ValueError into _AttemptBudget' || test "$?" -eq 2
"${ask[@]}" --ask-edit 'in fetch change ValueError into _AttemptBudget'
```

At `c56e4150` the latter preview matched the isolated change at
line 79. The same change followed from the outer name and
`--target-site 79:23`. The isolated edit alone would leave the
new exception undefined in the old file. The upstream change
also declares the class. In the [two fixed requests](../evaluation/reports/ocelot_native_20261229/role-history/five-ancestors.json)
the original outer names produced no incorrect edits, zero exact
changes without locations and one with a location. Neither
completed file was edited. The additional `fetch` instruction
has no credit in those scores.

The [library replay](../evaluation/reports/ocelot_native_20261229/role-history/library-ancestors-grade.json)
kept all 39 and 40 exact isolated changes. The completed files
received zero edits, including the Packaging repeat. The
[reverse run](../evaluation/reports/ocelot_native_20261229/role-history/library-ancestors-reverse-grade.json)
gave the same outcomes. The [tests](../tests/test_practice_history_migrated.py)
also exercise JavaScript, moved declarations, repeated names,
a conflicting target and a nested use as the only option.

## Reproduce the scores

Finish the [original history exercise](ocelot-finding-a-role.md#reproduce)
to create the two selections, the first answers and the shell function.
For each revision run the following with a fresh label. Use `named`
at `0a214a47` and `ancestors` at `c56e4150`. Keep the same
output directories and the `fields.json` from the original run.

```bash
label=ancestors
measure_edits .. "$out/five" "$label" --auto --named
measure_edits .. "$out/five" "$label-reverse" --auto --named --reverse
measure_edits "$LIB" "$out/libs" "$label" --auto --teachers .. "$out/five" --named
measure_edits "$LIB" "$out/libs" "$label-reverse" --auto --reverse --teachers .. "$out/five" --named
```
