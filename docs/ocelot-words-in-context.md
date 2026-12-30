# Which other uses can supply a missing word?

31 December 2026. The [field experiment](ocelot-field-transfer.md)
left a question about instruction. When teaching a change to a read,
does an instructor want words from assignments and method calls too?
Sometimes the only correct spelling is in an initializer. Sometimes
it is the name of a completely different operation.

[Learning Syntactic Program Transformations from Examples](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-examples/)
treats finding where an edit applies as part of learning the change.
The [PROSE interaction model](https://www.microsoft.com/en-us/research/project/prose-framework/interactivity/)
lets an instructor refine the constraints and inspect where outputs
came from. Here we can reuse a constraint that Ocelot has already
learned about a site. The instructor should decide whether that same
constraint also applies to sources of missing words.

## Experiment

Keep the existing word list by default. Allow the instructor to ask
for words witnessed inside the learned context. Show how much this
excluded. Record the choice with the evidence. Never infer a reason
to narrow the search from the fact that one answer would pass.

```mermaid
flowchart LR
 A[Demonstrations] --> B[Learn shared syntax roles]
 C[Source bytes] --> D[Read roles on each occurrence]
 B --> E[Compare roles at all matching sites]
 D --> E
 E --> F{Instructor requested the same context}
 F -->|Yes| G[Require a matching use of every word]
 F -->|No| H[Keep the original vocabulary]
 G --> I[Check the whole cost before ordering tests]
 H --> I
 I --> J[Verify edits and compare outcomes in both orders]
 J --> K[Report one answer or explain the uncertainty]
```

1. Use Python's own syntax for field access and whether a field
   supplies the function in a call. Teach reads, writes and calls
   separately and together. Distinguish passing a field as a
   function argument from calling the field itself.
2. Count each spelling once. Preserve every observation of the
   spelling when checking identical results elsewhere. Only count
   eligible input sites towards the cost. Trace evidence must reach
   an eligible occurrence. Never expand the budget to complete a
   search. Try a change of evidence mid-comparison.
3. Run the [same exercises](ocelot-field-transfer.md#repeat-a-run)
   with mixed quotes and a limit of 256, first without and then
   with the extra instruction. Keep the 18 mistakes, 13 controls,
   checks, grading and original files fixed. Record lost repairs,
   wrong patches, refusals and total work. These are exposed tasks.
4. In a separate example give the only right spelling outside the
   demonstrated role. Keep that loss visible. Test whether two
   answers can both pass weak checks after narrowing and what a
   stronger check changes.
