# Should a constant travel with the new example?

29 December 2026. Starting graph `013ec2e3`. In the
[rotation check](ocelot-related-examples.md#first-three-argument-transfer),
68 sites remained unfinished. On 47 of them the input differed from
an invariant argument in the examples, with no mismatch in the remaining
fixed fields or layout. Repeating a value can mean that it must be
constant. It can also mean that the examples did not vary that argument.

The [earlier question experiment](ocelot-conditional-functions.md)
compared predictions for different candidate functions on a single
input. Here the alternatives are outputs for a real observed record
in a file. Limit this experiment to named records.

## Plan before the first attempt

```mermaid
flowchart LR
  A[Teach a record edit] --> B[Identify unchanged evidence]
  B --> C[Find a new value at one or more ambiguous positions]
  C --> D[Compare copying the values and keeping the constants]
  D --> E[Ask about one record]
  E --> F[Validate the saved question and source]
  F --> G[Record the chosen example or exception]
  G --> H[Replay the lesson and measure other edits]
```

* Require the same field kinds. Every differing constant must occur
  once on each side of the established rule. Refuse ambiguous bindings
  and respect exclusions, group boundaries and the other scope checks.
  A question alone must never release the edit.
* Favour an example that could resolve the greatest number of similar
  records. Present two outputs and an option to leave the record alone.
  The missing positions are evidence for a question. They do not
  guarantee the effect of the answer.
* Bind each response to the request, the agent, the current lesson and
  the same input. Require fresh evidence after a change. Demonstrate
  after a restart, with a non-code case, a conflicting answer, a
  preserved example and a missing graph rule.
* Revisit all 51 rotations. Only the independent reviewer may see the
  expected output. When a proposed answer is correct, give it for
  exactly one site. Count the teacher's contribution separately.
  Compare complete files on the remaining sites, losses of earlier
  correct edits, additional correct edits, wrong edits and changed
  controls. Keep this development result separate from the original
  three-argument comparison. Test both outcomes on other inputs.
