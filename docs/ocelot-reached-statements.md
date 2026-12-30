# Can a failed check supply all the words in a demonstrated change?

31 December 2026. The [seat exercise](ocelot-local-substitutions.md#which-changes-did-the-tests-detect)
exposed six failures on Ozma `503508f6`. Each reached a call on
an uninitialized value. Use the unmodified parent and the original
test file. The inspected solution in `7e0c325f` guards that call.
This measures one change in the implementation. The revision has
many other changes. Nothing here assesses a new HTTP server.

## First try

Two demonstrations teach `guard reader channel close` and
`guard line tune play`. In each a single call on a property becomes
conditional on the value of that property. Save and reload. With
`guard self _stop_event set` and no line number the graph already
produced the historical hunk. With `guard ? _stop_event set` or
`guard ? ? ?` it withheld the change. The earlier
[word comparison](ocelot-locating-words.md) returned
`unsupported_word` without requesting any tests. Its missing output
needed another observation of the same role. Here every word
can be read from one earlier statement.

## Plan

```mermaid
flowchart TD
  A[Recover each word's observed positions from the examples] --> C[Match complete groups in their context]
  B[Record the source line of each field] --> C
  C --> D[Repeat the tests with line observations]
  D --> E[Intersect locations reached by each failure]
  E --> F[Require one supported completion within budget]
  F --> G[Retest the original and proposed versions twice]
  G --> H[Require the tested patch to change the selected region]
  H --> I[Compare the historical hunk and run independent checks]
```

* Keep all inferences about roles, phrases, regions, test budgets and
  the proposed change in the graph. Reuse the tests and edit review
  path. No new editor, language model, hard-coded names or line hints.
* Require the instructor to supply the operation, demonstrate the
  effect and authorize checks on trusted code. Allow holes only for
  words recoverable in the input. Test a different operation, a
  different word order and a non-code record.
* Challenge with missing and contradictory traces, distinct uses,
  already passing tests, an output-only word, different context,
  insufficient budget, stale evidence and a wrong or incomplete fix.
  Track how often the answer is withheld.
* Test actual historical files. Measure an additional obligation that
  the passing suite could miss. Give the graph neither the finished
  file nor a lookup table of possible answers.

## Result

With just `guard ? ? ?` after a restart the graph filled in
`guard self _stop_event set`. The six failing checks reached a
single matching region in `Seat.stop` at line 139. No test name,
line, object, field or method was supplied in the instruction. The
file, failing suite, operation, and two examples were supplied.
The [recorded patch and traces](../evaluation/reports/ocelot_native_20261229/reached-statement.json)
come from running the original tests on the real parent. The
observer recorded every line visited during each test call, including
the many lines in the constructor common to the six failures.

```diff
-        self._stop_event.set()
+        if self._stop_event:
+            self._stop_event.set()
```

Each of two coverage runs and two later uninstrumented runs on the
unchanged parent passed 16 of 22 tests. The proposed version passed
all 22 twice. The change was identical to one of 22 changed regions
in the implementation, including its address. The grader counted
contiguous non-equal blocks of lines using `SequenceMatcher` with
autojunk disabled. This exercise did not address the other 21
regions or the other four files. The historical fix was known.

Three further runs tested an additional requirement withheld
until grading. With a real `asyncio.Event` already present,
`stop()` must signal it. Removing the original statement entirely
would have passed all the supplied tests.

| Version | Original tests passed | Signals an initialized event |
| --- | ---: | --- |
| Original | 16/22 | Yes |
| Proposed | 22/22 | Yes |
| Delete the statement | 22/22 | No |

## What a question mark can mean

The [graph](../scripts/practice_reached.py) uses the demonstrated
positions of each word in the input. It forms the instruction from
each complete region, checks all repeated uses and the enclosing
context, and retains only regions whose first line was reached by
every failure. A word known only from the output cannot be inferred
this way. One region must survive. The normal placement and effect
checks run on the completed instruction. The proposed region must
stay the same throughout. A second placement cannot borrow the
first one's evidence. No budget allows the graph to skip a repeat
or silently choose among several reached regions.

The [other tests](../tests/test_practice_reached_migrated.py)
include an argument swap. Teaching both examples in a function
called `pick` led to a refusal in `offer`. Varying the names let
the graph fill in both arguments in the new function. A separate
test presents marks on a delivery record directly to the graph.
It reconstructs `by fin via eel` from fields ordered `eel`, `fin`
without a parser. That test checks the comparison request alone.

## Try it

Teach two examples in different functions with `--learn-edits`,
`--within`, `--unit 'function_definition.body/*'` and
`--describe-edit`. Add the second to the first lesson and save
the resulting session. With a trusted Python unittest file you can
use the same CLI on a different file. The patch is a preview.
Replace the example paths and phrase with your own.

```bash
python -m scripts.ocelot_code --root example --file notify.py \
  --load-session taught --within --ask-edit 'only ? if ? on ?' \
  --infer-word --test-edits test_badge.py --trial-budget 6 --explain
```

The CLI test in the [test file](../tests/test_practice_reached_migrated.py)
creates these inputs. For the historical pytest version, use the
[same environment as the seat test](ocelot-local-substitutions.md#try-it)
and a fresh output filename. This command executes the trusted
historical code and the extra observation after grading.

```bash
OZMA_NO_LLM=1 python -m evaluation.repository_coding.reached_statement ../ozma /tmp/reached-statement.json --check
```
