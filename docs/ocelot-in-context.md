# Completing a missing expression inside a learned edit

30 December 2026, Melbourne. Start at `b863e0ce`.

Ocelot [learned a collection expression](ocelot-collection-examples.md)
and passed the SDK test when a person supplied the surrounding
code and a helper. How much of that Python change can the graph
make when starting at parent `fbb6cf4b`?

[Smyth](https://arxiv.org/abs/1911.00583) uses examples from
assertions to fill holes in partial programs.
[Lee, Lee and Yi](https://popl26.sigplan.org/details/POPL-2026-popl-research-papers/54/Inductive-Program-Synthesis-by-Meta-Analysis-Guided-Hole-Filling)
study how the order of filling holes affects pruning.
Here the teacher can show where a loop and assertion belong
without also writing the expression that computes the answer.
A marked call inside that sketch can give the input expressions
in order. Use constraints from the actual source before treating
a fragment as a valid place to fill. The teacher supplies the
labels directly. There is one hole.

## First attempt

After seeing the change, a developer wrote pairs of demonstrations
for the setup, a nested test with a missing calculation, and a
third item in two tuples. Each pair varies names. The teacher
demonstrates the organisation of the test, method calls and new
layout names. Show the graph a position only in response to a
question about a matching body. Count all three previews separately
and check the whole file.

Two previews worked. Ocelot refused to insert the loop, saying
only that a name was reserved. Giving the teaching functions the
same local names for `limits`, `batch` and `ends` still failed.
The class defines a method called `check`. Reading `self.check`
does not read a local named `check`. A smaller example showed
the converse problem. Ocelot proposed changing `send(mode=z)`
to `send(mode, z)` in a function with a local `mode` even though
the demonstration read a global. It counted the keyword as
an existing use. Both mistakes concern binding, independently
of whether the program runs.

## Plan

```mermaid
flowchart TD
  A[Replay three taught edits on the original file] --> B[Compare binding roles in the graph]
  B --> C[Name the conflicts that require different examples]
  B --> D[Check placement and reparse the entire change]
  E[Give whole results on unrelated inputs] --> F[Ask for missing boundary evidence]
  F --> G[Induce an expression and check the readback]
  D --> H[Observe an addressed call with its local arguments]
  H --> I[Check names and bind the inferred program at this site]
  G --> I
  I --> J[Reparse the edited file and verify the argument mapping]
  J --> K[Test the module and controls on an isolated snapshot]
```

* Use existing syntax groups to distinguish attribute names and
  keyword labels from local reads. Respect true collisions, even
  when the same spelling is used both ways. Keep explicit review
  for a match within a larger body.
* Require a deliberate marker and location. Verify local operands,
  variable capture, stale source, order and multiplicity of reads,
  preservation of unrelated text and an independent program
  readback. No need to execute the target file for a preview.
* Compare the completed SDK module with the historical change.
  Try both boundary answers. Remove individual edits and check
  what an ordinary passing test run can and cannot detect. This
  is a guided exercise on an inspected example. The separate
  prose change in the SDK is outside this exercise.

## Try a marked expression

With the existing runtime on CPython 3.12 or newer, put an
undefined name where the expression should go. Give the argument
expressions in order. Here the teacher supplies a single table
and an integer. The table comes from an attribute. Run the
commands from the Ocelot root.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
mkdir "$work/src"
cat > "$work/src/show.py" <<'EOF'
def show(order, ceiling):
    return display(affordable(order.parts, ceiling))
EOF
cat > "$work/examples.json" <<'EOF'
{
  "name": "affordable",
  "parameters": ["rows", "budget"],
  "collection": {"fields": [["name", "text"], ["price", "integer"]]},
  "examples": [
    {"inputs": {"rows": [["cup", 5], ["dish", 8]], "budget": 6}, "output": ["cup"]},
    {"inputs": {"rows": [["pen", 7], ["pad", 1]], "budget": 3}, "output": ["pad"]}
  ],
  "probes": [{"rows": [["lid", 4]], "budget": 4}]
}
EOF
cli=(python -m scripts.ocelot_code --root "$work/src" --file show.py --target-site 2 --explain)
"${cli[@]}" --learn-function "$work/examples.json" --json \
  --save-session "$work/lesson" > "$work/first.json" || test $? = 2
q="$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' < "$work/first.json")"
"${cli[@]}" --load-session "$work/lesson" --answer-function "$q" '["lid"]'
cat "$work/src/show.py"
```

Ocelot proposes `display([name for name, price in order.parts if price <= ceiling])`.
The teacher supplied the tie input for this example. Omitting
`probes` lets the graph choose. A missing answer leaves the
placeholder unfilled. Use `LINE:BYTE` to distinguish calls
starting on one line, counting from one.

The [reader](../domains/function_site.py) uses the compiler to
observe which names are local. A marker has no previous result
to test. The [graph](../scripts/practice_collections.py) requires
unshadowed names, distinct arguments and a simple local name for
each scalar in the filter. Collection sources can be dotted paths.
The graph writes both the standalone expression and the version
with actual arguments. The reader translates the concrete names
back to the original vocabulary. The graph compares both terms
and checks all labelled inputs. The reader reparses the file and
checks the expression boundary. No preview executes the file.

This assumes ordinary Python scopes and data of the given types.
An attribute can be a property. Each sequence expression is read
once in order, but the teacher still has to verify what those
reads mean. The checks do not prove runtime types or immutability
of the environment. They can also reject a valid program when the
compiler supplies insufficient evidence.

## SDK results

The [original two runs](../evaluation/reports/ocelot_native_20261229/sdk-sketch-first.json) each
produced the setup and mixture changes. On [replay](../evaluation/reports/ocelot_native_20261229/sdk-sketch.json)
with the graph at `002997a9`, the first run reported the three
genuine differences in local scope. The second, with those names
in the demonstrated scope, produced all three edits. It left
`finished(self.q.output.layouts, ends, cap)` as directed.
The teacher selected line 301, byte 38, supplied the schema and
two example results, saved the question, restarted and answered
it. The inclusive answer gave the same Python syntax tree as
the upstream file. One line break and indentation differed.

| SDK version | Result in the 12-test module |
| --- | --- |
| Parent | Passed |
| Historical change | Passed |
| Complete preview, keep equality | Passed |
| Complete preview, omit equality | Six failing subtests |
| Omit setup | One error |
| Omit the new loop | Passed |
| Omit the longer mixed assignment | One error |

The original suite cannot require the new assertions. Checking
that each edit fixes a failing test would have rejected the loop.
The teacher provided **six demonstrations** totalling 2,158
bytes for both sides of the successful version, including the
nested loops, layout names and assertion. They confirmed the
body twice. Ocelot placed the taught edits, adapted the names
and inferred the missing calculation. This required more input
than writing the historical patch directly. No developer time
saving or ability to originate the requirement follows from this.

The [driver](../evaluation/repository_coding/sdk_sketch.py) saves and reloads
sessions between teaching and application. It compares only
after prediction and executes only the reviewed variants.
Omit `--check` to skip executing SDK code.

```bash
python -m evaluation.repository_coding.sdk_sketch ../ozma-sdk "$work/sdk.json" --check
```
