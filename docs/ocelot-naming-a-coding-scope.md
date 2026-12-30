# Naming the declaration that should change

31 December 2026. In the [field comparison](ocelot-finding-a-role.md)
the assisted learner recovered 21 isolated edits with both words and
40 with both words and a line and byte column. A declaration name is
easier to give and can survive line movement. The graph already
learns [enclosing words](ocelot-learning-instructions.md#what-the-graph-learns).
Can it learn how to use them with full commits and automatic field selection?

## Plan

```mermaid
flowchart TD
 A[Freeze a new instruction on the same files] --> B[Use existing enclosing words with no code changes]
 B --> C[Compare two spellings, a declaration name and a byte location]
 C --> D[Inspect stopped and partial previews]
 D --> E[Check which cases actually need new knowledge]
 E --> F[Try repeated names, changed nesting and conflicting contexts]
 F --> G[Repeat on another language and after a restart]
 G --> H[Replay the comparison and account for regressions]
```

Start at `38290e55`. For each demonstration and each request use
`in NAME change OLD into NEW`, with the same names already supplied
to teach from Git. Give the target name from the selected historical
declaration. Keep the original selection, grading, order control,
incompatible compiler checks and second teacher policy. A name is
additional guidance. Do not infer developer time savings or
independent task success. Preserve the original answers. Keep a
separate explicit location requirement for removal of a nested call.
