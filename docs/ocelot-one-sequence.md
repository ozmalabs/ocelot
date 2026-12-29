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
