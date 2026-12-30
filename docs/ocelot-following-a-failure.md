# Follow a failure into another function

31 December 2026. The [joint request](ocelot-sharing-a-keyword.md)
needed two tests to identify two declarations. In practice a public
caller may be the only way to see a failure. What evidence would
justify a second edit when the only visible failure count stays at one?

## Observation before changing the rules

At `2a2d24d0` give the existing four examples, the Ozagia parent
module and just `test_original` and `test_run`. Omit the check that
directly requests a new keyword from `dispatch_once`. In six readings
the graph refused to release an edit. I traced both unsuccessful
versions separately. Both had changed the outer function. Both
reached a new rejection of the same keyword at `dispatch_once`.
That name is the receiver in the graph's explanation of how it
would forward the option. This is a known case.

## Plan

```mermaid
flowchart TD
 A[Observe one rejected argument twice] --> B[Compare all taught operations]
 B -->|One passing version| C[Keep the ordinary result]
 B -->|One repeated unsuccessful edit| D[Observe that intermediate version twice]
 D --> E[Verify the test, signatures, keyword and learned receiver]
 E -->|Agree| F[Request both edits on the original version]
 F --> G[Repeat both single changes and their combination]
 G --> H[Check the first attempt really is part of the successful pair]
 H --> I[Freeze the file and check both held callers]
```

Use a new opt-in for a single Python file and one further call.
Keep the existing single and joint requests unchanged. The graph
must select the intermediate version, identify the second declaration
and authorize further measurements. The adapter can transport the
requested versions and observations. Do not infer the second change
from a function name alone. A repeated unsuccessful change might
have affected a check for an unrelated reason.

* Continue only after one demonstrated forwarding change failed
  identically twice. Require the same failed checks and the same
  verified rejection twice at the demonstrated receiver in the
  intermediate file. Resolve its unique original declaration even if
  the first edit moved the definition. Recheck the whole budget.
* Use the existing joint comparison on the original source, including
  the repeated singles. Withhold on an inconsistent trial, an unrelated
  instruction, a single winning version or changed evidence. Stop
  after the pair even if there is a third rejection.
* Try a different module and a decoy. Remove the second evidence,
  vary the target, change the budget and reverse declaration order.
  Test the command after a restart. Compare the old and new requests
  on Ozagia. No credit for a partial match. Count all checks and run
  the previously withheld caller tests separately.
