# Can a question replace typing a second edit?

30 December 2026. Start at `24b2a2a1`. The
[scope comparison](ocelot-teaching-scope.md) required two complete
edits for each new instruction. Try one edit and a different
request on another input. Ask the instructor to inspect a possible
second example.

[User interaction models for disambiguation in programming by example](https://www.microsoft.com/en-us/research/publication/user-interaction-models-disambiguation-programming-example/)
and [Interactive Program Synthesis by Augmented Examples](https://web.eecs.umich.edu/~xwangsd/pubs/uist20.pdf)
motivate making a choice concrete. A person who can judge one
example need not describe an abstract transformation.

## Plan

```mermaid
flowchart LR
 A[Show one edit and describe it] --> B[Name the lesson and request another edit]
 B --> C[Compare changed words with original and result fields]
 C --> D[Require one matching site and read back the candidate]
 D --> E[Display both versions and withhold the patch]
 E --> F[Instructor chooses use or keep]
 F --> G[Recheck the question and record the answer]
 G --> H[Relearn and verify the complete evidence]
 H --> I[Ask on a separate input after a restart]
```

* A lone observation may justify a question. It cannot justify
  its own answer. Require an explicit lesson and user response.
  Check a changed input word, a changed output word and stable
  connecting words. Protect local bindings and scope.
* Reuse the ordinary demonstration and approval machinery. Try
  stale questions, altered words, unsupported roles, competing
  sites, a declined edit, a restart and a non-code application.
* Reuse the eight [closed exercises](../evaluation/repository_coding/instructed_units.py).
  Show the second input and its description. Compare the proposed
  question with the entire second edit before allowing a teacher
  answer. Count missing and wrong questions. Only the third input
  tests subsequent use. Include the original negative controls.
