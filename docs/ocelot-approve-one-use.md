# Approve one use of an instruction

31 December 2026. Begin at `06794468`. In
[the second library exercise](ocelot-separate-library-check.md#named-changes)
the instructor supplied the enclosing name and both spellings.
Ocelot asked for clarification on 44 of 77 functions. In two cases
I inspected, a call was used as a statement. Both examples returned
a value. The graph identified the exact site and the missing
`return_statement` role. Naming the site did not resolve this.

The role can matter. A call used for its side effects may need to
stay unchanged. Giving a blanket answer has already caused
[unwanted edits in other files](ocelot-directory-history.md#an-answer-that-makes-a-lesson-worse).
Allow an instructor to see a single change in its context and approve
it once. Preserve both original examples. Ask again on the next
document.

## Plan

```mermaid
flowchart TD
 A[Record the unresolved question] --> B[Match the declaration and two field words]
 B --> C[Keep the missing context visible]
 C --> D[Check bindings, full document and competing sites]
 D --> E[Show one change and require a reply]
 E --> F[Save and restart]
 F --> G[Reproduce the question and check the reply]
 G --> H[Preview only the displayed occurrence]
 H --> I[Ask again in a new file]
 G --> J[Reject changed input, stale lessons and duplicate answers]
 I --> K[Measure the cost and effect of one reply]
 J --> K
```

Use the graph's [existing site review](ocelot-agree-on-scope.md)
and `--answer-edit`. A changed declaration, word, lesson, source,
binding or scope must invalidate the answer. Keep the default
preview conservative. The proposal is for one named grammar field,
with distinct input and output roles and a uniquely identified
location. Do not give the instructor a way to override syntax,
binding conflicts, ambiguity or existing results with this choice.

## Evaluation

Use the original teachers and teacher order on all named
[function and method requests](ocelot-historical-scope.md),
including the newer libraries. Retain every failure. Count a
question only when Ocelot offers a single reviewable change for
a missing context. Supply `use` mechanically to **every** such
question, including any wrong one. Give no positions or alternative
teachers. Do not consult the answer key to decide whether to reply.
Load the saved question again to answer it. Record the first patch
separately and check whether a new request on the unchanged source
returns to the original question. Repeat on the finished files.

Compare the unassisted response with the original graph, the
effect of the additional approval, the number of different edits,
the whole files, the completed-file controls and any failures.
Distinguish matching bytes from behavioral evidence. This is a
study of instructor control on familiar material. It cannot
estimate how often a human would accept the right change or how
much time the review takes.
