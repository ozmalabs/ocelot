# Learn a sequence from one example and a review

30 December 2026. Baseline `bbd3c9b3`.

The [SDK exercise](ocelot-guard-examples.md#an-sdk-test-with-a-missing-condition)
needed two examples per change. A short pair of statements such
as `request(m)` followed by `flush(n)`, replaced by `send(n, m)`, has
the same problem. Give the baseline one such example and a longer
function containing `request(x)` and `flush(y)`. It gives no location,
no question and no patch, even if you point to the enclosing body.

[SYDIT](https://people.cs.vt.edu/nm8247/publications/Meng2011.pdf)
uses surrounding statements and identifier mappings in a transformation
derived from a single edit. Ocelot already has [group boundaries](ocelot-contained-edits.md)
and [questions](ocelot-one-example.md). Use the former to find a new
part and the latter to check a possible mapping. A
[2026 comparison](https://arxiv.org/abs/2609.03592) distinguishes
how often a rule applies from how often it is correct. Record
matches, questions, approvals and further predictions separately.

## Plan

```mermaid
flowchart LR
 A[One complete example] --> B[Find an aligned sequence]
 B --> C[Ask for one location]
 C --> D[Show the proposed change]
 D --> E[Save and reload]
 E --> F[Keep as an exception]
 E --> G[Use as a second example]
 F --> H[Try other inputs]
 G --> H
 H --> I[Check behaviour and teaching cost]
```

* Infer a correspondence in the graph only for complete, distinct
  records with matching structure. Identify a unique source for
  each varied value. Respect names, enclosing groups and prior
  exceptions. Withhold a patch until the developer answers. Do
  not learn from unchanged surrounding statements.
* Check non-code records, classes, a several-line change, moved and
  repeated values, aliases, a stale answer, changed evidence, a
  conflicting answer, a previous decision to keep the code and a
  disconnected rule. Confirm a third use after a restart. Execute
  a separate controlled fixture and remove the proposal again.
* Repeat the guided SDK and Ozagia exercises with half the demonstrations.
  Record changes in effort and every new instruction. Keep these as
  development cases. Compare with separate, frozen repository examples
  before making any claim about general use.

## Using a single demonstration

In a working file, change one short function body. Here the
complete original body is `read(a)` followed by `record(b)`.
The replacement is `write(b, a)`. Use the
[standard setup](ocelot-coding-ability.md#learn-from-a-working-edit)
and run these commands from the Ocelot checkout.

```bash
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
printf 'def teach():\n    read(a)\n    record(b)\n' > "$repo/example.py"
git -C "$repo" add example.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm before
printf 'def teach():\n    write(b, a)\n' > "$repo/example.py"
printf 'def next_job(x, y):\n    start()\n    read(x)\n    record(y)\n' > "$repo/job.py"
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
ocelot=(python -m scripts.ocelot_code --root "$repo" --json)
"${ocelot[@]}" --learn-edits --file example.py --unit 'function_definition.body/*' \
    --save-session "$work/taught" > "$work/one.json" || test "$?" = 2
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/one.json")
"${ocelot[@]}" --file job.py --load-session "$work/taught" --recall-edits "$lesson" \
    --within --target-site 2:5 --save-session "$work/question" > "$work/ask.json" || test "$?" = 2
python -m json.tool "$work/ask.json"
request=$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' < "$work/ask.json")
```

The address identifies the beginning of the body. Omitting
`--target-site` asks for candidates. Here the changed part is
at lines 3 and 4. The graph offers `write(y, x)` and the original
two statements. Check the alternatives before answering. Use
`keep` to protect this part, or try `use` as follows.

```bash
"${ocelot[@]}" --file job.py --load-session "$work/question" --answer-edit "$request" use \
    --save-session "$work/confirmed"
printf 'def another(p, q):\n    read(p)\n    record(q)\n    finish()\n' > "$repo/third.py"
"${ocelot[@]}" --file third.py --load-session "$work/confirmed" --recall-edits "$lesson" \
    --within --target-site 2:5
```

The final preview calls `write(q, p)` and leaves `finish()` intact.
No demonstration included either of these names. The
[graph tests](../tests/test_binding_transfer_migrated.py)
check a kept example, missing teaching rule and altered evidence.
The [adapter tests](../tests/test_code_practice_migrated.py)
check the behaviour of a different method and the syntax of the
whole result. One question can teach a new use only when a varied
value has a unique source in the original. Reuse at several output
positions is possible. The graph declines competing locations inside
the same body and refuses to guess which copy of a repeated input
to use.

## Guided comparison

At `28f319ae`, each step used **one** of the original demonstrations.
The instructor selected a body, inspected the new example and
answered `use`. The reports count one confirmation per distinct
target and count example approvals separately. For each Ozagia
file the driver first approves one example, then reloads and
selects all matching locations, including that first one.

| Previously inspected change | Example bytes before → now | Selected locations | Additional approvals | Predictions beyond approved examples |
| --- | ---: | ---: | ---: | ---: |
| [SDK test](../evaluation/reports/ocelot_native_20261229/sdk-layouts-single.json) | 2,152 → 1,132 | 2 | 2 | 0 |
| [Ozagia methods](../evaluation/reports/ocelot_native_20261229/ozagia-single.json) | 322 → 162 | 6 | 1 | 5 |
| [Ozagia lambdas](../evaluation/reports/ocelot_native_20261229/ozagia-single.json) | 654 → 325 | 2 | 1 | 1 |

All three files still matched exactly. The SDK used the same three
labels for the condition. Both injected defects were detected, and
the unchanged test missed both. The example text still exceeds
the 705 added bytes in the SDK case. On its own, saving keystrokes
on the second demonstration cannot establish a developer time
saving. Ozagia was checked for file identity only.

```bash
python -m evaluation.repository_coding.guided_layouts "$study/sdk-layouts-single.json" --single --check
python -m evaluation.repository_coding.guided_ozagia "$study/ozagia-single.json" --single
```

Omitting `--check` skips executing the SDK tests. Omitting `--single`
repeats the original two-example studies.
