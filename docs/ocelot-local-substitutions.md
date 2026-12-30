# Can an edit change a local name together with all its uses?

31 December 2026. Start at `ed961f24`. In the
[field history](ocelot-field-history.md), renaming a single
attribute in a test left the mock and its assertions inconsistent.
Try to teach the entire test change. The inspected target is
`tests/multiseat/test_seat.py` in Ozma `7e0c325f`. Start from
`503508f6eb0bcb26facfa575f5cc44c622582b75`. Supply the method,
mock, factory, attribute and callback names. This is one of five
changed files. The server implementation is outside the exercise.

## Before trying it

Use the [existing declaration exercise](ocelot-named-declarations.md)
for the method name. In the body, a variable changes in its
assignment and in two later statements. Demonstrate those changes
on different receivers. Keep the intervening operation and the
setup from the parent file. Use the
[inner instructions](ocelot-reused-identifiers.md#what-needed-fixing)
and record what happens before adding any rules.

```mermaid
flowchart TD
 A[Two smaller examples per operation] --> B[Save the graph and restart]
 B --> C[Locate the whole affected region]
 C --> D[Check what names enter or leave the scope]
 D --> E[Verify every use in the supplied sources]
 E --> F[Ask to review the proposed change]
 F --> G[Parse again and confirm the binding effect]
 G --> H[Apply both previews and compare the complete file]
 H --> I[Check which omissions fail the test]
```

1. Try an unrelated use outside the edit, an occupied name, partial
   demonstrations, a changed question, a second file, a nested
   binding, a second application and a non-code record. A location
   cannot resolve a conflict in what the name denotes.
2. Keep names and code from Ozma out of the graph rules. Measure
   instruction words, confirmations and locations. Give the learner
   neither the finished file nor a program for making these edits.
3. After recording the proposed patches, compare the whole file
   and run the affected test in isolation with the old and new
   implementation where available. This cannot assess the omitted
   server changes, Windows compatibility or the full project suite.
