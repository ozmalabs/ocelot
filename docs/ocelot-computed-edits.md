# Can an edit use a function Ocelot already learned?

30 December 2026. Start at `735430d3`.

The [assertion study](ocelot-measured-comparisons.md) reused
an approved edit when the new number stayed fixed. What if
the numbers keep changing? At the start the agent had already
learned and confirmed `next_id(n) = n + 1`. We showed it the
changes from `read(3)` to `read(4)` and `read(7)` to `read(8)`.
It returned `unbound_output` on `read(12)` with lines,
`call/argument_list` and `call/*`. The same thing happened on
comparisons with `comparison_operator`. None elicited a question.

## Plan

[DreamCoder](https://people.csail.mit.edu/asolar/papers/EllisWNSMHCST21.pdf)
and [AbstractBeam](https://arxiv.org/abs/2405.17514) study reuse
of learned programs. Here one part of the graph has already
confirmed an expression. A second part can ask whether that
expression accounts for an otherwise unexplained change. The
teacher supplies both the function examples and the edit examples.
Do not add any function or operation for these particular numbers.

```mermaid
flowchart LR
 A[Learn a function on named inputs] --> B[Confirm on new evidence]
 B --> C[Find the agent's live unary operators]
 D[Show edits with different numerical results] --> E[Locate one unexplained changing field]
 C --> F[Require exact replay of every demonstration]
 E --> F
 F --> G[Check other fields and protected examples]
 G --> H[Evaluate the candidate operators on an unseen input]
 H --> I{Do all answers agree}
 I -->|Yes| J[Read the output back and show a preview]
 I -->|No| K[Withhold and show the disagreement]
 L[Withdraw or change an earlier lesson] --> C
```

1. First try the ordinary binding lesson. For the new use, require
   aligned layouts, one changed field and distinct demonstrated
   inputs and outputs. Preserve every other field. Restrict text
   to canonical decimal integers. Preserve the distinction between
   an integer and its spelling. Check intermediate values as well
   as the answer.
2. Verify ownership, confirmation, current examples and the
   actual program, including dependencies, across save and load.
   Changing any of these can change which operators fit. A new
   competing lesson can invalidate a confident prediction. Surface
   that disagreement and keep past requests auditable.
3. Check a numeric record outside programming, then Python,
   JavaScript and Rust source as text. Try a fresh file and an
   unrelated one. Withhold on unsupported inputs, contradictory
   or withdrawn evidence and arithmetic outside the allowed range.
4. Replay changes in the five sibling histories separately. Count
   teaching, already inspected data and all wrong suggestions.
   Compare with an ordinary constant replacement and a fixed
   difference when appropriate. Do not count a verified synthetic
   example as a successful library ticket.

## Which changes count?

Freeze the first graph at `cf0d4ff6`. Eight source and CLI checks
cover examples, questions, repeated use, different files and
restarts. There is an important limit to arithmetic as an edit.
Calling the same operator twice can change a program twice. Without
a selected target the graph asks before applying a calculation to
an earlier result in the same file. Match on the record and path
so moving the line does not authorise repeating the change.

The inventory uses the same five tips, 2,000 first parents and
file exclusions as the [comparison study](ocelot-measured-comparisons.md).
Of 2,363 aligned pairs available across Python, JavaScript and Rust,
64 changed just one canonical decimal integer token. Five revisions
had three or more such changes, with at least two distinct inputs
and two distinct results. Three of the five have a constant difference.
The two Ozagia revisions include assertions seen earlier.

* Before looking at the individual pairs, fix the teaching order by
  inventory position then source line. Show the first change and
  the first later change with both a different input and a different
  output. Use full lines. Review all remaining sites and count any
  additional changes separately. Report how many new inputs were
  available. Include a run without any prior function lesson.
* Independently teach four functions from integer examples, adding
  one, subtracting one, doubling and squaring. Confirm each with new
  inputs. Compare to copying the first output or applying the first
  difference at the known positions. These two controls receive
  addresses. Also run the agent with addresses.
* Separately teach a comparison from one example in each of the
  two familiar Ozagia revisions. Take the earliest from the earlier
  revision and the last from the later one. Try the three remaining
  single comparisons with and without addresses. All three answers
  have been seen during earlier studies. Report any incorrect or
  unrelated changes even when the required edit was predicted.

## First result

[Full lines at cf0d4ff6](../evaluation/reports/ocelot_native_20261229/computed-first.json)
gave **zero of 14** remaining changes, even with target lines.
Three had inputs different from both examples. Three revisions
had no common line layout. One had a matching subtraction which
did not apply to the remaining site. In the other revision no
function fit. Copying the first answer at the exact positions
would give four right and ten wrong. Repeating the first
difference would give 11 right and three wrong.

The separate comparison exercise exposes another problem.
Learning the addition led to proposals at the six remaining
assertion lines and **59 other lines**. Applying the lesson to
the SDK found the right assertion and two unintended changes.
The other Ozagia file got the wrong answer and 16 unintended
changes. The remaining comparison used a different operator
and was left alone. With addresses the two unintended batches
went away. The wrong answer remained. Teaching that a value
usually increases cannot supply the intended result for a
particular assertion.

When we supplied a token view and precise byte positions in a
follow-up, eight of 14 were correct. Seven repeated inputs.
Without the addresses there were 103 extra lines and one wrong
target. Keep this as a diagnostic for the next replay.

## Revision to try

* Separate agreement on the function from agreement on its use.
  Ask for scope when there are several live candidates in a
  document, or when the only field is the number itself.
  Explicitly selected positions must still pass ordinary checks.
  A batch of raw records has no application sites.
* Try `--unit auto`. Let the graph choose a single shared leaf
  when different values of that role change to different results
  in the same way. Require typed alignment on every input. Check
  the same operation on ordinary records with abstract role names.
  Do not hardcode language-specific token names.
* Repeat every comparison, retaining the controls, with and
  without byte addresses. Keep cases with missing scope, mixed
  results and no solution in the count.

## Replay with a learned operator

[The second replay](../evaluation/reports/ocelot_native_20261229/computed-history.json)
uses `64c1b0e0`. The revision, input digests, teaching order and
controls matched the first run. The graph considers equally
positioned tokens of one role, a common range in both documents
and an operator that accounts for all the changes. Two views of
the same set of positions are equivalent. Prefer fewer positions
and withhold on different sets tied for first. The resulting
lesson still has to pass ordinary replay and scope checks.

| Revision | After teaching | Correct with auto and positions | What happened |
| --- | ---: | ---: | --- |
| Ozagia `3b4fd4ee` | 3 | 3 | All three reused a demonstrated input. |
| Ozagia `f76fc1ae` | 5 | 5 | One new input, four repeats. |
| Ozma `36841216` | 1 | 0 | An enclosing role was missing. |
| Ozma `4d415786` | 1 | 0 | The context changed. The first difference would have given the wrong answer. |
| Ozma Studio `4f2785ce` | 4 | 0 | No confirmed function fit the examples. |

No other lines changed. None of the five complete sets of files
matched history. Without the prior lessons or without addressed
tokens, there were **zero** proposals. A teacher supplied 36
integer results for four operations before the ten edits. The
shift control, with addresses, needed much less teaching and
gave more right answers alongside its three wrong ones.

On the three separate comparisons the graph made no changes
without a location. With one it matched the entire SDK file,
still proposed the wrong value for the Ozagia assertion and
left the different comparison alone. This is a reason to
check an assertion against intended behaviour independently.

## Try a calculation

From the checkout, with the [practice environment](ocelot-native-learning.md#environment-for-the-history-exercises),
teach an expression and confirm it using another input. The JSON
files give results only. Neither contains a formula.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
printf 'stock(8)\nlimit = 9\nuse(10)\nskip(11)\n' > "$repo/inventory.py"
git -C "$repo" add inventory.py
git -C "$repo" -c user.name=Demo -c user.email=demo@example.test commit -qm initial
run_practice() { python -m scripts.ocelot_code --root "$repo" "$@"; }
first_lesson() { python -c 'import sys,json; print(json.load(sys.stdin)["lesson_ids"][0])'; }
cat > "$work/teach.json" <<'EOF'
{"name":"cost","parameters":["n"],"examples":[
  {"inputs":{"n":-4},"output":17},{"inputs":{"n":-2},"output":5},
  {"inputs":{"n":0},"output":1},{"inputs":{"n":1},"output":2},
  {"inputs":{"n":3},"output":10},{"inputs":{"n":7},"output":50}]}
EOF
echo '{"examples":[{"inputs":{"n":5},"output":26}]}' > "$work/check.json"
run_practice --learn-function "$work/teach.json" --save-session "$work/draft" \
    --json > "$work/first.json"
run_practice --lesson "$(first_lesson < "$work/first.json")" --learn-function "$work/check.json" \
    --load-session "$work/draft" --save-session "$work/confirmed"
```

Change two numbers, save the question and choose just one
of the two remaining numbers. The first command returns 2
for a question. The second should preview `use(101)`, leave
`skip(11)` alone and keep the working file intact.

```bash
printf 'stock(65)\nlimit = 82\nuse(10)\nskip(11)\n' > "$repo/inventory.py"
run_practice --learn-edits --unit auto --file inventory.py \
    --load-session "$work/confirmed" --save-session "$work/asked" \
    --json > "$work/question.json" || test "$?" -eq 2
run_practice --recall-edits "$(first_lesson < "$work/question.json")" --file inventory.py \
    --load-session "$work/asked" --target-site 3
```

Use trusted local sessions. Saving a session after the preview
retains the proposed outputs. Only that session can recognise
those outputs in the same file. A proposal is no evidence that
someone applied or tested the edit.

## Reproduce the replay

Prepare the private comparison inputs as in the
[comparison study](ocelot-measured-comparisons.md). Use a fresh
directory with the pinned sibling histories available in `..`.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.comparison_history "$out/conditions" --prepare ..
python -m evaluation.repository_coding.computed_history .. "$out/conditions" "$out/replay.json"
```

Use `6962b9d9` for the first report. Both runs work from Git
blobs and apply previews only in a temporary directory. The
new column `selected_tokens` supplies the line and one-based
byte column of each intended token. No repository code runs.
