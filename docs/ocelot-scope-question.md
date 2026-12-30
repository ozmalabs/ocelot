# Ask where the change applies

30 December 2026. Start from `fabb8891`. In the [previous
comparison](ocelot-select-structure.md#repeat-on-the-same-files)
the graph sometimes found the same explanation in two different
roles. One role might include every use of an expression. The other
might include only the uses in an assignment. The examples can fit
both. A teacher might know the answer without knowing either
grammar name.

## Plan

* [User Interaction Models for Disambiguation in Programming by Example](https://www.microsoft.com/en-us/research/publication/user-interaction-models-disambiguation-programming-example/)
  asks directed questions about examples in the intended data.
  Here a useful question should point to a real unchanged occurrence
  that distinguishes two rules. A difference on an unrelated constant
  is of no use.
* [Ambig-SWE](https://arxiv.org/abs/2502.13069) separates detecting
  missing information, asking about it and using the answer.
  Count how many files fall into each group and retain what a user
  would have to supply.
* [SWE-Clar](https://arxiv.org/abs/2610.31854) separates assessment
  of clarification from implementation. In our much smaller exercise,
  measure whether the chosen address discriminates between scopes.
  Separately check the resulting edits and whether they transfer.

```mermaid
flowchart LR
    A[Two equally supported readings] --> B[Compare the demonstrations]
    B --> C[Find actual occurrences where they disagree]
    C --> D[Keep only occurrences matching the input shape]
    D --> E[Show one question and save]
    E --> F[Check the answer against the same files]
    F --> G[Recheck the selected lesson and preview]
    G --> H[Repeat in a new file]
    C --> I[Withhold on indistinguishable readings]
    B --> J[Withhold on different explanations]
```

1. Keep the last experiment's files, controls, demonstrations and
   grader. First check every automatic patch is unchanged. Submit
   questions before computing any answers. Restrict this experiment
   to a pair of competing scopes for the same transformation.
2. In a **separate** teacher step, give one bit per question.
   Does the proposed start address belong to a remaining expected
   replacement? Use only the locations of held changes to answer.
   Never give the previous supplied unit or replacement bytes to
   the learner. Try the other answer from a separate copy to check
   whether the answer affects the interpretation.
3. Score the proposals again. Report every error, lost success
   and remaining ambiguity. Separate automatic and supervised
   results. Keep the earlier all-approved comparison unchanged.
4. Include tests away from the history for a changed working file,
   a changed original, missing evidence, a prior answer, a different
   agent, the absence of a graph rule and a later file. Verify the
   human-readable command in a checkout with the editor hidden.
