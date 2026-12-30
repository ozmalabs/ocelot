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
