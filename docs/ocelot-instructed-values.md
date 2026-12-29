# Giving Ocelot the new values

30 December 2026, Melbourne. Start at `a7ea0e60`.

Two new paths in Ozma `9480e11d` met the [line study](ocelot-linked-edits.md#check-how-often-those-six-lessons-help-elsewhere)
criteria. The six saved lessons produced nothing on either.
After that check we inspected the changes. These are guided exercises.

## Change a scoring expression

The developer supplied [two before and after examples](../evaluation/repository_coding/guided_ozma.py)
totalling 282 bytes. They show a membership bonus becoming a weight
that falls with position in a list. The names of the collection, item
and property all change across examples. The agent receives the original
JavaScript file in a separate process and no target positions.

* With `ternary_expression` the graph cannot bind the new expression
  as a whole. With `arrow_function/*` the lesson works on the examples
  but misses the more complicated function.
* With `ternary_expression/*` the graph can see which parts to reuse.
  It changed just line 11 of `discovery.js`. The file matched exactly.
  Applying the lesson again proposed no further edits.
* The new ranking check from Ozma failed on the parent. With the
  generated patch all four Node tests passed. The agent neither
  wrote nor saw those tests. The study handled one expression in
  a single file of a 33-file commit.

## Instructions for a table

In the second file each change adds a different label to a list
inside a string. One goes at the beginning and three go at the end.
The first example cannot supply the other three labels. Can a teacher
provide the four values once each and teach the operation separately?

```mermaid
flowchart LR
 A[Observe paired edits] --> B[Match a key shared by both records]
 A --> C[Find which new value appears in the second edit]
 C --> D[Learn order and separator]
 B --> E[Replay each complete pair]
 D --> E
 E --> F[Reload and supply new values]
 F --> G[Ask which matching record to edit]
 G --> H[Check new record and untouched neighbours]
```

Use the existing paired lesson interface and graph operations. Teach
from unrelated records first. Change the separator, the order, the
key or the source in a matched pair. Test an ambiguous explanation,
Unicode, an existing label, malformed output and contradictory evidence.
The adapter can check syntax and exact round trips. It must never
choose a join, a key or an edit. Keep the examples, values, selected
sites and response from the agent separately countable. Test the
result on the scenario list in Ozma, including unrequested rows.

## Separate confirmations

The [first table replay](../evaluation/reports/ocelot_native_20261229/ozma-confirmed.json)
used the graph at `cb674517`. It found the single correct destination
four times. After four confirmations the whole Python file matched.
The teacher supplied two pairs for each order (522 bytes across
both versions), then four instructions (197 bytes across both
versions) with the row names, order and new labels. The examples
must match the layout. Putting the tuples on one line lost the
matches on multiline tuples. The graph can decline the edit even
when the key is shared.

Can it handle all four in one request? Give every first change,
no lesson IDs and no destination positions. Require at least
one varying shared key for every edit. If any change has no match,
several matches or a disagreement, withhold the whole batch.
Two requests for one row must also stop it. Recheck the evidence
after an interrupted run. Compare with manual confirmations and
test the generated table separately with a different set of rows.

## One joint preview

At `47b4ab1e` the same four instructions reproduced the [same
file](../evaluation/reports/ocelot_native_20261229/ozma-keyed.json)
with no lesson IDs, order of application or target positions. The
developer chose `tuple/*` as the unit. Each instruction changed an
existing tuple containing a scenario name by adding the placement
and label. For example, `('Gaming',)` became
`('Gaming', 'back', 'accessible')`. The names, placements and labels
came from the teacher. The roles of `back` and `front` came from the
examples. They have no special meaning in the graph.

The [CLI test](../tests/test_code_practice_migrated.py) also checks
two keys in the opposite order and confirms that a third row stays
unchanged. [Record tests](../tests/test_binding_transfer_migrated.py)
cover a protected row, a disagreement, a missing key, duplicate
names, a new lesson during the review and a missing final rule.
A single candidate with no shared key still requires confirmation.

To repeat both guided changes, use a private directory and the
[study environment](ocelot-native-learning.md#environment-for-the-history-exercises).
The example below runs tests from the pinned commit. Omit
`--check` for file comparisons only.

```bash
python -m evaluation.repository_coding.guided_ozma "$study/ozma-keyed.json" --check
```

The Node tests ran with Node 26.13.1. The Python table comparison
checks file identity. It does not exercise the full UI or measure
a time saving. In particular, directly editing four strings once
would cost less typing than supplying all the examples.

## Try a batch

Use the [usual setup](ocelot-coding-ability.md#learn-from-a-working-edit).
Teach two pairs of edits in one file. Then change two keys and
use the lesson in a new process on a table in a different order.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
printf "('Cat',)\n('Cat', 'walnut oak')\n('Dog',)\n('Dog', 'iron lead')\n" > "$repo/show.py"
printf "('Wed',)\n('Sat',)\n" > "$repo/list.py"
printf "[('Sat', 'green'),\n ('Thu', 'blue'),\n ('Wed', 'pink')]\n" > "$repo/days.py"
git -C "$repo" add show.py list.py days.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm before
printf "('Cat', 'elm')\n('Cat', 'walnut oak elm')\n('Dog', 'zinc')\n('Dog', 'iron lead zinc')\n" > "$repo/show.py"
python -m scripts.ocelot_code --root "$repo" --learn-edits --file show.py --unit 'tuple/*' \
  --teach-pair 1 2 --teach-pair 3 4 --save-session "$work/state"
printf "('Wed', 'plum')\n('Sat', 'mint')\n" > "$repo/list.py"
python -m scripts.ocelot_code --root "$repo" --learn-edits --file list.py --file days.py \
  --unit 'tuple/*' --load-session "$work/state" --follow-keys
```

Expect `green mint` and `pink plum`. Thursday stays blue. Repeat the
last two commands with `Fri` in place of `Sat`. The agent withholds
the whole preview because Friday is missing. Add `--json` to see
the evidence for each change in `links`. The command leaves the
files unmodified in both cases.
