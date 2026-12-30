# What else needs to change when a row is added?

30 December 2026. Start at `67c758e1` with the existing
[linked edits](ocelot-linked-edits.md). The teacher can already
show two first edits, two follow-ups and where to apply the next
change. Sometimes a file already contains dozens of examples.

## Evidence and limits

Two inspected [single-example previews](ocelot-choose-a-unit.md#an-example-without-a-grammar-name)
reproduced the first part of an OzmaOS change. They added one
or two names to an ordered list. The other part of each change
added corresponding lines elsewhere. The parent file at
`d9bbb9d3` has 37 earlier pairs. At `79f5222d` it has 41.

[A Structural Model for Contextual Code Changes](https://arxiv.org/abs/2005.13209)
asks what comes next in a partial edit. [Next Edit Prediction](https://arxiv.org/abs/2508.10074)
uses recent edits and the surrounding code. A [study of editing in
Copilot](https://arxiv.org/abs/2611.33314) uses the same representation
for nearby and distant edits. We can ask the narrower question of
whether a relation observed inside one document predicts both the
location and the contents of a further change. A historical match
does not show why the rows belong together.

## Plan

```mermaid
flowchart LR
 A[Original and working rows] --> B[Find a single insertion]
 B --> C[Compare complete runs of earlier rows]
 C --> D[Learn a binding from every aligned pair]
 D --> E[Replay all pairs and check each added row]
 E --> F[Ask about a unique continuation]
 F --> G[Reload and confirm against the same file]
 G --> H[Check the patch and the resulting behaviour]
```

1. Use the same graph operations as the other practice lessons.
   Present typed fields, line boundaries, indentation and syntactic
   context. Keep the search, pairing, learning, refusal and question
   in the graph. No language-specific templates or names.
2. Test first on records outside programming. Require agreement
   across all prior rows, a variable shared across the two roles,
   distinct examples and a unique placement. Try duplicates,
   inconsistent order, changed constants, an ambiguous destination,
   edits at both ends, multiple additions and an already updated file.
3. Exercise the CLI on a small Python example. Test the old and
   proposed behaviour on new inputs. Include a changed file after
   the question and a missing graph rule. No file writes by Ocelot.
4. Start the two OzmaOS trials with the **saved partial patches**,
   without copying any line from the historical result. Give no
   grammar, mappings or addresses. Count an approval as assistance.
   Compare the whole files, then try again on the completed versions.
   Keep both cases as development examples.
