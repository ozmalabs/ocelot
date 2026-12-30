# What if the instructor knows what is wrong but not the replacement?

30 December 2026. Freeze the first comparison at `7d38da43`. In
[the two-function repair](ocelot-joint-functions.md) the instructor
specified each signature and provided input and output examples.
Keep the damaged Ozagia module and the trusted checks. Withhold
the names of the helpers and the right field.

## What the existing learner can do

Teach the [instruction learner](ocelot-learning-instructions.md)
two examples using the Python `subscript/*` unit. Change
`bag["original"]` to `bag["wanted"]` in an assignment and
`row["old"]` to `row["new"]` in a return statement. Describe
each as `read bag original as wanted` or `read row old as new`.
Two demonstrations confined to the same return statement made
the scope too narrow. Keep that as a control.

After a restart `read task phase as id` works. The learner protects
two other occurrences inside assertions. It tries the two eligible
sites separately and together. The 36 project tests leave 3, 6 and
0 failures respectively. The pair restores the reference file.
With `project` or `depends_on` in the last position, each attempt
still fails six tests. An ordinary `?` is a literal word. It also
leaves six failures.

## Design and checks

[The Plastic Surgery Hypothesis](https://www.earlbarr.com/publications/psh.pdf)
investigates how often source changes reuse existing material.
[Getafix](https://arxiv.org/abs/1902.06111) studies how context
helps apply patterns learned from earlier repairs. Here the
lesson must explain which word is missing and where the graph
can look for values. The tests distinguish replacements.

```mermaid
flowchart TD
 A[Two described changes] --> B[Learn the role of each word]
 B --> C[Request one missing output word]
 D[Observe source units in the new file] --> E[Find other values in the same input role]
 C --> E
 E --> F[Try the completed instructions against the same tests]
 F --> G[Repeat in reverse order]
 G --> H{One stable success with live evidence}
 H -->|Yes| I[Show the full instruction and one preview]
 H -->|No| J[Withhold the patch]
```

1. Keep `--ask-edit` literal. Opt into completing a single missing
   word. Require one live taught instruction, a corresponding
   input position and a bounded list of words from matching source
   units. Do not supply alternative field names or target lines.
2. Use the existing placement and observation rules on the original
   file for each instruction. Neither a changed observation nor a
   partial repair can support a preview. Check unrelated objects,
   more than one passing word, two passing locations, changed
   evidence and withdrawing a lesson during selection.
3. Compare explicit and missing words on the same Ozagia input.
   Repeat with the weak checks and after the repair. Independently
   apply the patch, check every byte and keep the repeated-ID tests
   out of selection. Include an unrelated kind of edit and a
   counterexample where the correct word is absent from the source.
