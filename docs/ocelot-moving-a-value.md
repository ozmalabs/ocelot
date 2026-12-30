# Ask whether a value should move

30 December 2026. Start at `03c05eb3`. The [earlier guided
edit](ocelot-repeated-groups.md) needed two hand-written examples
and two site selections. Can the graph use the two edits already
visible in the file? Both moved the same quoted directory inside
a call. That is consistent with a fixed directory, a variable
that should travel with each call, and a change specific to
those two locations.

[Directed questions about real inputs](https://www.microsoft.com/en-us/research/publication/user-interaction-models-for-disambiguation-in-programming-by-example/)
give the teacher a concrete decision when several rules fit.
[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-examples/)
learns syntax transformations from examples. Here the teacher
will see the exact candidate move before choosing whether the
example applies.

## Plan

```mermaid
flowchart LR
 A[Freeze existing edits and project checks] --> B[Locate the smallest change on a repeated edge]
 B --> C[Check a whole value has just one origin and destination]
 C --> D[Rebuild each demonstration with all other fields preserved]
 D --> E[Offer the new location for review]
 E --> F[Ask about the first unfamiliar value]
 F --> G[Learn only from an explicit answer]
 G --> H[Retest after restart and withdrawal]
 H --> I[Repeat on independent records in both directions]
 H --> J[Compare earlier project exercises]
```

* Start from the same working snapshot as the earlier exercise.
  Use `--learn-edits --within`. Supply no syntax name, further
  demonstration, coordinate or expected answer. Reload the
  lesson before requesting candidates. Choose the first offered
  location. Selecting the location alone must give no patch.
* Compare `keep` and `use` on the same question in separate
  processes. Accept the latter for this exercise. Apply only
  that one preview to the temporary working file. Reload, then
  select all remaining offers. Require no more questions about
  the same value. Check for repeated suggestions. Compare to
  history only after the last response. Execute only known
  versions of the inspected module.
* Withhold changes through mismatched operators or groups, with
  duplicate sources, after a stale answer and after losing the
  necessary evidence. Check a different language and data
  outside code. Distinguish questions, teacher choices and
  actual edits from unassisted completion.

The [baseline](../evaluation/reports/ocelot_native_20261229/source-only-before.json)
selected `binary_operator.left/*`. It reported `need_grouped_record`
and offered no site. The original five tests passed. Only two of
six nested cases worked. Run the [exercise](../evaluation/repository_coding/repeated_groups.py)
with `--original-only --check` to compare.

## Result

At `bb820545` the [graph](../scripts/practice_relocation.py)
found one complete operand beside a group and the same item
inside the replacement. It checked the unchanged fields,
the order and boundaries of the groups, and the enclosing
operations on both records. It could recover both demonstrations.
The original examples never varied the quoted directory. The
graph therefore asked about moving the variable it encountered.

The [repeat](../evaluation/reports/ocelot_native_20261229/source-only-after.json)
on Ozagia `8267c65b` offered both sites on lines 319 and 322.
Selecting the first offered two alternatives.

| Choice | Fragment |
| --- | --- |
| `keep` | `Path(manifest_dir) / default_dir` |
| `use` | `Path(default_dir)` |

Keeping the original produced no patch. Accepting the change
produced a patch at line 319 alone. After applying that preview
in the temporary copy and restarting, the teacher selected line
322. The graph reused the answer for the same value. The result
matched the complete historical file byte for byte. Repeating
the request produced no further sites.

| Instruction after the two original edits | Extra source bytes | Selected sites | Answers | Nested cases passing |
| --- | ---: | ---: | ---: | ---: |
| No guidance | 0 | 0 | 0 | 2/6 |
| [Additional examples](../evaluation/reports/ocelot_native_20261229/chain-now.json) | 128 | 2 | 0 | 6/6 |
| Accept the first offered change only | 0 | 1 | 1 | 4/6 |
| Reuse that answer at the other site | 0 | 2 | 1 | 6/6 |

The five upstream tests passed in every case. The teacher already
knew the fix. We have measured the amount of additional instruction
in this example. We have no evidence here that Ocelot can diagnose
the bug from the symptom or choose the right checks.

The [component tests](../tests/test_practice_relocation_migrated.py)
also use routing records, Python and JavaScript. Both directions of
nesting worked. Two raw records with crossing or reversed groups
initially elicited questions. The graph now checks that a later
group either follows an earlier group or fits inside it. Neither
malformed record is offered. An adjacent pair still works.

## Try a question

In a temporary Git checkout commit the two removed lines as
`show.py` and then make the additions. Put the two unchanged
calls in `orders.py`.

```diff
-see(pack(base) + "tag" + a + b)
-see(pack(base) + "tag" + c + d + e)
+see(pack("tag") + a + b)
+see(pack("tag") + c + d + e)
```

```python
see(pack(base) + name + k)
see(pack(base) + name + m + n)
```

From the Ocelot checkout, set `repo` to that temporary repository
and `states` to a fresh directory outside it. Record the lesson ID
from the first command as `lesson`. Read the question on the second
command and record its request ID as `request`. An open question
returns exit code 2.

```bash
run=(python -m scripts.ocelot_code --root "$repo" --json)
"${run[@]}" --learn-edits --within --file show.py --save-session "$states/taught"
review=(--file orders.py --recall-edits "$lesson" --within)
"${run[@]}" "${review[@]}" --load-session "$states/taught" --target-site 1:5 \
  --save-session "$states/asked"
```

If the proposed move to `pack(name)` is intended, accept it and
inspect the next site.

```bash
"${run[@]}" --file orders.py --load-session "$states/asked" \
  --answer-edit "$request" use --save-session "$states/accepted"
"${run[@]}" "${review[@]}" --load-session "$states/accepted" --target-site 2:5
```

The second preview uses `pack(name)` at line 2. Both are previews.
A different value prompts a new question. Withdrawing the answer
restores the question. The rule checks up to 16 observations and
up to 32 outer repetitions. Each input record it examines is
limited to 256 fields and 128 groups after isolation.
