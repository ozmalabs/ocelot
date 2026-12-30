# Can words locate the scope of a demonstration?

30 December 2026. Start at `874826c8`.

An instructor can [teach a new expression](ocelot-learning-instructions.md)
using a grammar selector, but must understand how the parser groups
fields. The [automatic selector](ocelot-choose-a-unit.md) looks for
a similar occurrence in the file. A short, self-contained example
often has only a single occurrence.

[REFAZER](https://arxiv.org/abs/1608.09000) studies how to rank
different abstractions of an observed change.
[Agentic Generation of AST Transformation Rules for Fixing Breaking Updates](https://arxiv.org/abs/2606.24446)
measures reuse on other clients as well as successful compilation.
Here the alternative abstractions are views of a single change.
Use the words in the demonstration to tell which fields the learner
should be able to see. Judge the choice on subsequent requests.

## Plan

```mermaid
flowchart LR
 A[Show an edit with a description] --> B[Locate every range explaining the change]
 B --> C[Observe different depths of each range]
 C --> D[Count words naming inputs and new fields]
 D --> E[Choose a supported view or request a scope]
 E --> F[Learn from the second demonstration]
 F --> G[Try new words after a restart]
 G --> H[Compare patches and unchanged controls]
```

* Keep the earlier behaviour with no description. Expose the same
  syntax views available by explicit name. Reuse the existing rules
  for evidence, instruction learning, site choice and replay.
* Count a view only when it contains the edit, exposes evidence
  about both the input and the requested result, and leaves other
  occurrences aligned. Require a choice between genuinely different
  tied views. Check unrelated record kinds too.
* Compare the first lesson with `--unit auto` and a chosen selector
  on the same demonstrations. Load the saved lesson and supply
  the same new request in both arms. Include calls in Python,
  JavaScript and Rust, changes to lists with different lengths,
  and an expression in a guard. Withhold the expected file and
  test a repeated request and an unfamiliar instruction. Run the
  same comparison on the two previously inspected SDK and Studio
  changes. No fresh independent work is claimed here.

## Using the selector

On the first demonstration use `--unit auto` with `--learn-edits` and
`--describe-edit`. See [the full command sequence](ocelot-learning-instructions.md).
The second demonstration loads that session and names the lesson.
There is no need to repeat the selector. The first observation
selects the scope. The second still has to justify the meaning and
direction of the instruction.

The graph asks for ranges accounting for the whole edit. For
each occurrence the adapter exposes the available grammar fields,
nested child paths and terminal tokens. The graph requires a word
referring to the original or its stable enclosing name and a word
appearing in the new part but absent from the original fields.
Among qualifying views it prefers the most distinct words, then
the most [observable sources of copied values](#when-the-new-value-already-occurs-nearby),
then the narrowest original span. It tries to keep unmentioned
subtrees intact. Ties with different records or different boundaries require
a choice. The JSON `selection` shows the unit, count of visible
words and equivalent names.

For `send(user)` becoming `post(user)` the selected view is `call`.
Here the argument list stays whole. With another demonstration
the agent can learn to change `add(items[index], size)` to
`emit(items[index], size)`. A lesson changing a keyword inside
the list needs a deeper view.

A literal match can be coincidental. Auto selection uses only
the first edit and can choose a scope that a later demonstration
contradicts. Start a new lesson with an explicit unit if that
happens. The comparison is bounded to a single edited occurrence,
up to 128 source fields on each side of the proposed range,
32 child levels and 1,024 candidate readings. If the words lack
a cue on either side, supply the unit yourself.

## Results

[Before](../evaluation/reports/ocelot_native_20261229/instruction-scope-before.json)
the graph declined all eight first demonstrations. With an explicit
unit, all eight produced the intended edit after two demonstrations.
[After](../evaluation/reports/ocelot_native_20261229/instruction-scope.json)
both methods produced all eight exact previews. Neither changed any
of the 16 controls. These are small constructed exercises.

On the [closed file replay](../evaluation/reports/ocelot_native_20261229/taught-auto.json)
both target lines still matched, with no manual locations or grammar
names. For SDK `9ad77016` the graph chose `parameters/default_parameter`.
For Studio `ad76155c` it chose `parenthesized_expression/*`. Neither
changed either control. Both files still need other edits. The
improvement is in the amount of instruction required.

From the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises)
run the following.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.instructed_units "$out/choices.json"
python -m evaluation.repository_coding.taught_words --auto .. "$out/real.json"
```

## When the new value already occurs nearby

Here the teacher describes two name changes and shows that one
name also comes from an argument. Use the
[practice environment](ocelot-native-learning.md#environment-for-the-history-exercises).
This example also runs with only the runtime, adapters and seeds.

```bash
set -euo pipefail
work="$(mktemp -d)"
repo="$work/src"
git init -q "$repo"
printf 'def draw(device, frame):\n    return lib.fetch_bytes(frame, device.view)\n' > "$repo/a.py"
printf 'answer = assets.encode_bytes(scene, screen.lens)\n' > "$repo/b.py"
printf 'cost = pricing.rate(order, buyer.level)  # keep\n' > "$repo/use.py"
git -C "$repo" add --all
git -C "$repo" -c user.name=Guide -c user.email=demo@example.org \
  -c commit.gpgSign=false -c core.hooksPath=/dev/null commit -qm examples
cli=(python -m scripts.ocelot_code --root "$repo")
printf 'def draw(device, frame):\n    return device.fetch(frame, device.view)\n' > "$repo/a.py"
"${cli[@]}" --learn-edits --file a.py --unit auto --explain \
  --describe-edit 'change lib fetch_bytes to fetch' \
  --save-session "$work/first" --json > "$work/report" || test "$?" -eq 2
lesson="$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/report")"
printf 'answer = screen.encode(scene, screen.lens)\n' > "$repo/b.py"
"${cli[@]}" --learn-edits --file b.py --lesson "$lesson" \
  --describe-edit 'change assets encode_bytes to encode' \
  --load-session "$work/first" --save-session "$work/trained"
"${cli[@]}" --file use.py --load-session "$work/trained" \
  --ask-edit 'change pricing rate to quote'
git -C "$repo" diff --exit-code -- use.py
```

The graph selects `call/*` in the first example. `device` occurs
in the unchanged arguments with the same type as the new field.
`selection.copies` counts distinct values with this evidence, even
when more than one position could supply a value.
It excludes syntax punctuation, formatting gaps, words in the
instruction and fields in the replaced span. The count affects
what the learner can observe. It does not establish a binding.
Here the second demonstration supports a common source. The
third file gets one suggestion, `buyer.quote(order, buyer.level)`,
including the original trailing comment. The CLI leaves the
original file untouched.

A [separate test](../tests/test_code_practice_migrated.py)
uses JavaScript assignments. The index in `drafts[key]` supplies
the argument to `storage.register(key)` on the right. When the
examples disagree about which field supplies the argument, the
lesson stays unresolved. When the first example has two copies of
the index, the graph withholds a trial until you show another
example. If both examples use identical indices, the lesson works
on `drafts[key][key]` and leaves `drafts[first][second]` alone.
A wider view may also capture an incidental same-valued field or
keep a fixed layout, so always try new data.

### The Studio receiver

The [substitution exercise](ocelot-substitution-history.md#a-confirmed-location-and-a-misleading-success)
exposed this line in `graph/gpu_desktop.py` at `a0851648`.
In a [separate replay](../evaluation/repository_coding/studio_receiver.py),
the two demonstrations above teach a fresh learner. Each request
loads the saved graph in a new process. The instructor supplies
the file with one line left to change and the words
`change native render_bytes to render`.

| Demonstrations | Unit | Result |
| --- | --- | --- |
| Return and assignment, earlier graph at `0c9d3b30` | Automatic, chose `attribute` | Could not infer a source for the receiver |
| Same, earlier graph | Teacher specified `call/*` | Exact file |
| Two returns with the same enclosing name | Automatic, chose `call/*` | Asked about the assignment in another function |
| Return and assignment | Automatic, chose `call/*` | Exact file |
| Assignment alone at `5350dfa6` | Automatic, then one review | Exact file after approval |

The [recorded check](../evaluation/reports/ocelot_native_20261229/studio-receiver.json)
changed `native.render_bytes(snapshot, self.camera)` to
`self.render(snapshot, self.camera)` at line 67. It left the other
module access at line 91 alone. Asking about an absent module or
repeating the request on the result gave no patch. The project
tests passed four of four both before and after the edit. A
separate observation distinguishes the two versions. Originally
both frames used the one-off renderer. With the suggested edit
both reached the injected renderer with the expected arguments.
Both versions rejected a stale snapshot.

Only one of 15 inserted lines in this file was left for Ocelot.
The exercise supplies the other files at the target revision for
testing. It measures reuse on an inspected change. The original
19-file comparison still counts this as withheld.

On a trusted Studio checkout run the following command from Ocelot.
Omit `--check` to skip project execution. Reproducing all four
passes needs EGL, GLES3, Tk and Xvfb.

```bash
python -m evaluation.repository_coding.studio_receiver ../ozmastudio "$(mktemp -d)/report.json" --check
```
