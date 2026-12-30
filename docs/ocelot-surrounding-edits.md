# Learning what to keep between two additions

30 December 2026. Start at `22385768`.

[Ozagia](ocelot-call-history.md) added a project plan preview
in `1b954697`. The observer runs once before the plan is computed
and once after. Start from the new module with **just those two
calls removed**. The developer has seen this commit. The planner,
observer, their definitions and all validation already exist.
Can two much shorter examples teach where those calls belong?

The [earlier block learner](ocelot-contained-edits.md) requires
the same groups at the same offsets in its examples.
[Refazer](https://arxiv.org/abs/1608.09000) studies how to
generalise syntax edits across programs. Here the question is
which part can vary in size if all demonstrations keep it intact.
Use only the existing graph operations and already observed
groups, including examples outside programming.

## First trial

Show `one = plan_project_wave(x)` and
`two = plan_project_wave(a, b, limit=2)`, each between
calls to `observe_all()` in the new version. The inputs use
bodies of small functions with the observer in local scope.
Both ordinary recall and `--within` give `inconsistent_layout`
on Ozagia and on a shorter function using a different keyword.
The view `function_definition.body/expression_statement/assignment/call`
can leave the arguments as one field but still needs the whole
body to match. It declines the larger body.

The Ozagia module has nine tests at the pinned revision. Eight pass
with the gap. All nine pass on the upstream change. They also all
pass with both calls on the same side of planning. Count order
separately from the number of observations.

## Plan

```mermaid
flowchart TD
 A[Observe at least two pairs of different widths] --> B[Find one intact child copied into each result]
 B --> C[Check identical additions on each side and replay every group]
 C --> D[Identify the smallest common variable group]
 D --> E[Learn the stable outer fields and context]
 E --> F[Match one complete child of a larger record]
 F --> G[Check bindings and reject partial or duplicate applications]
 G --> H[Ask which enclosing record to use]
 H --> I[Insert both sides and verify all groups after parsing]
 I --> J[Check the fixture, the upstream tests and the actual event sequence]
```

Use the same two demonstrations throughout. Test the effects of
a changed name, different scope, lost groups, extra or partial
insertions, ambiguity, removal of a graph rule, new arguments
and an altered example after restart. Do not edit Ozagia or
make dispatches. Observe an in-memory plan over fixed records
and the before and after calls in a temporary checkout.

## Try a different argument list

Use the [usual setup](ocelot-coding-ability.md#learn-from-a-working-edit)
from the Ocelot repository. The first command after teaching asks
which body to change. The second confirms the offered body and
prints a patch. Neither command executes the examples.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
printf 'def run_one(observe_all):\n    one = plan_project_wave(x)\ndef run_two(observe_all):\n    two = plan_project_wave(a, b, limit=2)\n' > "$repo/show.py"
git -C "$repo" add show.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm before
printf 'def run_one(observe_all):\n    observe_all()\n    one = plan_project_wave(x)\n    observe_all()\ndef run_two(observe_all):\n    observe_all()\n    two = plan_project_wave(a, b, limit=2)\n    observe_all()\n' > "$repo/show.py"
python -m scripts.ocelot_code --root "$repo" --learn-edits --unit 'function_definition.body/*' \
  --file show.py --save-session "$work/state" --json > "$work/lesson.json"
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/lesson.json")
printf 'def work(observe_all, data, cap):\n    verify(data)\n    planned = plan_project_wave(data, maximum=cap)\n    return planned\n' > "$repo/app.py"
recall=(python -m scripts.ocelot_code --file app.py --root "$repo"
        --load-session "$work/state" --recall-edits "$lesson" --within)
"${recall[@]}" --json || test "$?" -eq 2
"${recall[@]}" --target-site 2:5
```

The enclosing body starts at `2:5`. Ocelot finds the assignment
on line 3. It preserves the new variable and arguments, puts an
observation on each side and leaves the other statements alone.

## How the graph treats a variable part

The [graph terms](../scripts/practice_surround.py) look for two
different lengths after the fixed layout fails. The whole original
item must be copied exactly once. All demonstrations need the same
two additions with the same group boundaries. The graph removes one
group from each original in turn and compares what remains. It
keeps only a unique smallest common variable part. One other field
must vary and a literal of the same kind must stay fixed. Here
the assignment target varies, the planner name stays fixed and
the argument list can change in both width and structure.

With `--within` the graph checks for a single match per body. It
declines if either insertion already exists as a complete sibling,
even across a comment. It also checks the shared enclosing roles,
local names and the complete arrangement after the insertions.
The source reader compares that arrangement with a fresh parse.
[Tests](../tests/test_practice_surround_migrated.py) cover both
example orders, additional nesting inside the slot, altered names,
missing evidence, competing sites and conflicting demonstrations.
The same rules transfer an edit to larger parcels in a shipping log.

The limits are 16 examples, 64 original groups and 128 resulting
fields per example. A literal name need not refer to the same
object in another program. Checks that look different or live
inside another statement can have the same effect. A repeated
sibling elsewhere in the block can also be intentional. The
teacher must review the proposed behaviour.

## Guided result

The [first attempt](../evaluation/reports/ocelot_native_20261229/surrounding-edits-first.json)
and [rerun](../evaluation/reports/ocelot_native_20261229/surrounding-edits.json)
supply identical demonstrations, **324 bytes** across both versions.
The earlier graph returned no change even after confirmation.
On reload the new graph found lines 474–475, requested
confirmation of the enclosing body at `447:5` and restored the
reviewed file byte for byte. The teacher supplied the planner and
observer names, both example insertions, the unit and one approval.
Only two lines were missing. All six controls remained untouched,
including the wrong planner name and each incomplete repair.

| Source under test | Upstream tests passed | Observations in the right order |
| --- | ---: | --- |
| Both removed | 8/9 | No |
| Only before or only after | 8/9 each | No |
| Both before or both after | 9/9 each | No |
| Reviewed file, identical to the proposal | 9/9 | Yes |

The [evaluation](../evaluation/repository_coding/surrounding_edits.py) independently
applies the patch in a temporary directory. With `--check` it runs
the trusted revision and five fixed variants in separate temporary
trees. One additional test records calls to the real planner and
the in-memory observer. Its expected sequence is alpha, beta,
plan, alpha, beta. The agent receives no test results. Two runs
produced identical reports.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.surrounding_edits ../ozagia "$out/report.json" --check
cmp "$out/report.json" evaluation/reports/ocelot_native_20261229/surrounding-edits.json
```

## Rewriting the parts around an expression

Start at `461f0027`. The [Studio replay](ocelot-integration-review.md#repeat-the-five-checks)
lost the worker selection on one live update. A teacher suggests
writing a new file beside the old one and renaming it when complete.
Use the existing single-writer fixture in its own temporary directory.
The teacher has read the test. Keep the sibling checkout untouched.

Two demonstrations taught the import of `rename`. Two more
showed how to change a write with a simple payload. That lesson
matched two of the three updates to active feeds. It also matched
two initial writes. Even selecting the exact three updates left out
the important one, which serializes an object with several fields.
With a plain value in one demonstration and a call in the other,
the graph reported `inconsistent_layout`. Teaching a whole
statement block also missed the nested updates.

### Plan

```mermaid
flowchart LR
 A[Compare paired examples] --> B[Find a shared group that varies in size]
 B --> C[Learn the change to the other fields]
 C --> D[Require exact replay of every pair]
 D --> E[Reload and locate candidates]
 E --> F[Confirm locations and reparse]
 F --> G[Check Studio with a delayed write]
 F --> H[Check different records and Python]
```

Teach and request the change with `--within`. Keep the graph
responsible for the choice of group and what to copy. Use the
existing grammar, Python observer, CLI and engine unchanged.
Require a unique explanation, one complete preserved group,
a varying field outside it and a shared anchor. Reject changed
structure, ambiguous locations, repeated application, contrary
evidence and lost scope. Look for effects outside the lesson.

Measure the first answer on all six writes before choosing the
three updates. Independently check the patch and exercise the
browser with the original assertions. Hold the second file open
empty for 220 ms during its update. Compare an unchanged test,
the partial edit and the full change. This tests one failure
mode. It cannot promise reliable timing for general writers.

### Teaching the graph

Use the [usual environment](ocelot-native-learning.md#environment-for-the-history-exercises).
Give two demonstrations in which the same inner operation has
arguments of different lengths. Vary the destination independently
of those arguments. Use `--within` when teaching and recalling.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/work"
git init -q "$repo"
printf 'send(x, pack(key))\nsend(y, pack(7, urgent=True))\n' > "$repo/show.py"
git -C "$repo" add show.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm before
printf 'notify(x, pack(key), x)\nnotify(y, pack(7, urgent=True), y)\n' > "$repo/show.py"
run=(python -m scripts.ocelot_code --root "$repo")
"${run[@]}" --file show.py --learn-edits --unit 'expression_statement/*' \
  --within --save-session "$work/shown" --json > "$work/first.json"
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/first.json")
printf 'send(archive, pack(initial))\nsend(client, pack(rows[k], *extra))\n' > "$repo/use.py"
recall=("${run[@]}" --file use.py --load-session "$work/shown" --recall-edits "$lesson" --within)
"${recall[@]}" || test "$?" -eq 2
"${recall[@]}" --target-site 2:1
```

The first recall lists `1:1` and `2:1` and proposes nothing. After
you select the second statement it keeps the archive call intact
and previews `notify(client, pack(rows[k], *extra), client)`.

The [graph](../scripts/practice_subtree.py) looks for a complete
subtree on each side of every example. It requires one unique
smallest group that leaves the surrounding field types and group
boundaries aligned. It learns where to reuse one other field.
At least one example must show that field is independent of the
group. A shared literal of the same kind anchors the match.
Every example must replay exactly. The graph checks the new
surrounding fields against its stored shape, puts the actual
subtree and its descendants in the new place and supplies the
expected structure for a fresh parse.

The [tests](../tests/test_practice_subtree_migrated.py) include
changing a routing note around a list of items. They remove
individual rules, reverse the examples and change the evidence
after a successful trial. A new target with two matches inside
one unit still needs a narrower lesson. A position restricts the
proposal to eligible matches. Always check the actual changed
sites. The learner does not enforce semantic equivalence or
understand filesystem operations.

### Studio result

**Follow-up.** A later run lost the trend even with the complete
writer change. A [controlled replay](ocelot-concurrent-update.md)
reproduced the failure by changing the file between two reader
operations. A second lesson taught Ocelot to handle this case.

The [earlier attempt](../evaluation/reports/ocelot_native_20261229/studio-updates-first.json)
and [replay](../evaluation/reports/ocelot_native_20261229/studio-updates.json)
use the same source, units and examples. The two import examples
cost 268 bytes across both versions. The simple write examples
cost 280 bytes. The alternative pair with a call in the second
example cost 296 bytes. The instructor chose the syntax units,
the temporary file convention, the rename and all three updates.
This is a guided change to a test fixture.

With the rules at `77ba1516`, Ocelot identified all six writes
for review. It changed the three confirmed updates on lines 531,
536 and 549 and kept the three initial writes intact. Repeating
the request made no further change. We checked the whole module
against the instructor’s expected file before running any tests.

| Copy of Studio `ad76155c` | With the second update delayed |
| --- | --- |
| Unchanged | Failed at the empty trend on line 533 |
| Import and the two simple writes | Same failure |
| Import and all three writes | Passed, including both screen sizes, both feeds and display checks |

The full proposal also passed under normal timing. Our first
timing probe used the displayed revision number to identify an
input. The source counter starts at eight. The probe detected
that it had introduced no delay, so we discarded that run and
counted publications to the second file instead. The
[driver](../evaluation/repository_coding/studio_updates.py)
requires a pause on the live path for each control and on the
temporary path for the full proposal. It changes no assertions.
A concurrent writer or a reader opening a file during replacement
could behave differently. The test covers this one interruption.

The first six-exercise replay stopped in the partial control
while waiting five seconds for a browser download at line 235.
That precedes the delayed writes. We reduced the number of
concurrent background test processes and reran all six exercises
with the original timeout and assertions. The rerun reproduced
the recorded controls and passes. We did not establish the cause
of the timeout.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.studio_updates ../ozmastudio "$out/report.json" --check
cmp "$out/report.json" evaluation/reports/ocelot_native_20261229/studio-updates.json
```
