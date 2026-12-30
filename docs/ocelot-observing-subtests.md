# What failed before the final assertion?

31 December 2026. Using the seven real SDK tests in
[the parameter exercise](ocelot-introduce-parameter.md), the graph
refused every request. At `e06bd9c0` removing either of the two
new parameters gave six failures. Just four reported a rejected
keyword. The other two ended in an assertion about missing work.
In both, the test had already observed errors inside `subTest`.
The guest observer kept only the last traceback per method. An
earlier disagreement could be lost for the same reason.

## Plan

```mermaid
flowchart TD
 A[Retain the three unsuccessful SDK comparisons] --> B[Observe each subtest failure in order]
 B --> C[Read the verified rejection for each failed subtest]
 C --> D[Require agreement on name, target and path]
 D --> E[Allow a following failed assertion to remain a test obligation]
 E --> F[Compare every candidate on the complete suite]
 F --> G[Repeat both SDK requests and the missing validator control]
 F --> H[Introduce a conflicting call or an unrelated assertion]
```

Keep a single callback unchanged. Bound the sequence and expose
only the exception kind, subtest marker and ordinary call metadata.
Require the first error to be a rejected keyword in a subtest and
all subtest failures to yield the same rejection. Allow one final
ordinary assertion after those failures. Give no special treatment
to the SDK or a particular test name. A disagreement, foreign call
or missing subtest observation cannot identify a declaration.
The complete method must pass twice after the edit, including that
last assertion. Check the path with synthetic cases and real Python
subtests. Do not edit, select or skip any upstream tests.

## Observed changes

The six [real subtest controls](../tests/test_practice_keywords_migrated.py)
initially failed. A final assertion erased a real earlier rejection.
The converse was also possible. A last rejection could hide a
different earlier error. At `8167b644` all six passed, as did eight
malformed input checks. When a repaired call still left the final
assertion failing the graph measured both attempts and returned no
patch. It spent just two readings on conflicting or incomplete calls.

The [observer](../scripts/ocelot_keyword_calls.py) reports up to
32 ordered callbacks per method without test arguments, values or
messages. An overlong series supplies no call evidence.
The [graph](../scripts/practice_keywords.py) verifies each call
against the declaration and checks that the reports agree. It
retains the method as a single obligation in the score.

The [first SDK result](../evaluation/reports/ocelot_native_20261229/introduce-parameter/sdk-initial.json) recorded
three withdrawals. In the [repeat](../evaluation/reports/ocelot_native_20261229/introduce-parameter/sdk-replay.json),
both direct changes passed all seven tests twice. The method needing
a validator now identified the keyword and still withheld the edit.
The observer's new digest changes the hash of measured runs, even for
single failures. The [Funcy control](../evaluation/reports/ocelot_native_20261229/introduce-parameter/funcy-replay.json)
changed only this hash. See [how much was supplied](ocelot-introduce-parameter.md#results).
