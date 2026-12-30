# Can a question replace typing a second edit?

30 December 2026. Start at `24b2a2a1`. The
[scope comparison](ocelot-teaching-scope.md) required two complete
edits for each new instruction. Try one edit and a different
request on another input. Ask the instructor to inspect a possible
second example.

[User interaction models for disambiguation in programming by example](https://www.microsoft.com/en-us/research/publication/user-interaction-models-disambiguation-programming-example/)
and [Interactive Program Synthesis by Augmented Examples](https://web.eecs.umich.edu/~xwangsd/pubs/uist20.pdf)
motivate making a choice concrete. A person who can judge one
example need not describe an abstract transformation.

## Plan

```mermaid
flowchart LR
 A[Show one edit and describe it] --> B[Name the lesson and request another edit]
 B --> C[Compare changed words with original and result fields]
 C --> D[Require one matching site and read back the candidate]
 D --> E[Display both versions and withhold the patch]
 E --> F[Instructor chooses use or keep]
 F --> G[Recheck the question and record the answer]
 G --> H[Relearn and verify the complete evidence]
 H --> I[Ask on a separate input after a restart]
```

* A lone observation may justify a question. It cannot justify
  its own answer. Require an explicit lesson and user response.
  Check a changed input word, a changed output word and stable
  connecting words. Protect local bindings and scope.
* Reuse the ordinary demonstration and approval machinery. Try
  stale questions, altered words, unsupported roles, competing
  sites, a declined edit, a restart and a non-code application.
* Reuse the eight [closed exercises](../evaluation/repository_coding/instructed_units.py).
  Show the second input and its description. Compare the proposed
  question with the entire second edit before allowing a teacher
  answer. Count missing and wrong questions. Only the third input
  tests subsequent use. Include the original negative controls.

## Try a question

Use Bash from the repository root with the
[practice dependencies](ocelot-coding-ability.md#learn-from-a-working-edit).
Change one file by hand. Show a new request on a different file,
naming the lesson explicitly. Exit code 2 means the agent needs help.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
printf 'send(user)\n' > "$repo/first.py"
git -C "$repo" add first.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm original
printf 'post(user)\n' > "$repo/first.py"
printf 'fetch(order)\n' > "$repo/second.py"
printf 'add(items[index], size)\n' > "$repo/third.py"
ocelot_review_edit() { python -m scripts.ocelot_code --root "$repo" "$@"; }
ocelot_review_edit --file first.py --learn-edits --unit auto \
  --describe-edit 'route send through post' --save-session "$work/one" \
  --json > "$work/a" || test "$?" -eq 2
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/a")
ocelot_review_edit --file second.py --ask-edit 'route fetch through read' \
  --lesson "$lesson" --load-session "$work/one" \
  --save-session "$work/two" --json > "$work/b" || test "$?" -eq 2
python -c 'import json,sys; print(json.load(sys.stdin)["questions"])' < "$work/b"
```

Expect `use` to show `read(order)` and `keep` to show
`fetch(order)`. Until you choose, the lesson has one demonstration
and cannot handle an independent request. Check the actual text
before continuing. If the change is right, approve that **one**
occurrence. Try the last request with no lesson ID.

```bash
request=$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' < "$work/b")
ocelot_review_edit --file second.py --load-session "$work/two" \
  --answer-edit "$request" use --save-session "$work/three"
ocelot_review_edit --file third.py --load-session "$work/three" \
  --ask-edit 'route add through emit'
```

The last patch suggests `emit(items[index], size)`. No source file
is written by these commands. To decline the example use `keep`
instead of `use`. This records a counterexample. Supply a second
full edit before expecting further use of that lesson.

## Limits and results

The graph tests one substitution on the changed region of the
demonstration, retaining the untouched edges of the new input.
It can also try a pure insertion before an unchanged closing
sequence. It requires distinct words, one or more fixed words,
a changing input or enclosing name and a changing value introduced
by the edit. A repeated word, changed scope or competing site can
prevent a question. Use `--target-site LINE:BYTE` to select one
occurrence if necessary.

The reader parses the option before display and again on approval.
The graph checks the original request, snapshot, evidence and
record and relearns from both examples. If they conflict, a
teacher's choice alone cannot enable a general prediction. The
same rules handle a shipment record with unfamiliar words in
[the graph tests](../tests/test_binding_transfer_migrated.py).

| [Eight small exercises](../evaluation/repository_coding/instruction_review.py) | Correct second option | Third edit after approval | Unwanted edits |
| --- | ---: | ---: | ---: |
| [Before](../evaluation/reports/ocelot_native_20261229/confirm-before.json) | 0 of 8 | No approvals | Not tested |
| [After](../evaluation/reports/ocelot_native_20261229/confirm.json) | 8 of 8 | 8 of 8 | 0 of 16 |

The evaluation approves an option only when it reconstructs the
entire second result. The controls repeat the request on the
finished file and try an unfamiliar phrase. The exercises were
already known. This shows a reduction in typing for those examples.
It does not establish that Ocelot could select the task or supply
the instructions on its own.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.instruction_review "$out/options.json"
```

## Where a new value can come from

The [Studio replay](ocelot-teaching-scope.md#the-studio-receiver)
also starts a separate session with just this demonstration.

* Show `answer = assets.encode_bytes(scene, screen.lens)` becoming
  `answer = screen.encode(scene, screen.lens)`.
* Describe the example as `change assets encode_bytes to encode`.
* Ask for `change native render_bytes to render` with the saved
  lesson on the partly completed file.

The new value `screen` came from the example's second argument.
At `6764f00a` the trial treated it as a constant. At `5350dfa6`
the graph uses the corresponding field of the new argument in
the [question](../evaluation/reports/ocelot_native_20261229/studio-receiver.json).

```diff
-native.render_bytes(snapshot, self.camera)
+self.render(snapshot, self.camera)
```

These are two choices for a reviewer. The question produces
no patch. Answering `keep` also produces no patch. Answering `use`
on the same saved question produces the exact file. Reloading
the accepted session and asking `change pricing rate to quote` on
a fresh assignment gives `buyer.quote(order, buyer.level)`.

The graph needs the same field arrangement and compatible groups
to suggest carrying a different value. A wider insertion can
retain a repeated field with the same type, value and distance
from the closing sequence. When several original fields could
supply the new value, give another demonstration instead.
Possible sources remain visible during automatic selection. This
prevents a narrower view from turning an ambiguous value into a
literal. A genuine constant could still coincide with a value in
the old input, so inspect the question before accepting.
