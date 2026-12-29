# Can an edit use a function Ocelot already learned?

30 December 2026. Start at `735430d3`.

The [assertion study](ocelot-measured-comparisons.md) reused
an approved edit when the new number stayed fixed. What if
the numbers keep changing? At the start the agent had already
learned and confirmed `next_id(n) = n + 1`. We showed it the
changes from `read(3)` to `read(4)` and `read(7)` to `read(8)`.
It returned `unbound_output` on `read(12)` with lines,
`call/argument_list` and `call/*`. The same thing happened on
comparisons with `comparison_operator`. None elicited a question.

## Plan

[DreamCoder](https://people.csail.mit.edu/asolar/papers/EllisWNSMHCST21.pdf)
and [AbstractBeam](https://arxiv.org/abs/2405.17514) study reuse
of learned programs. Here one part of the graph has already
confirmed an expression. A second part can ask whether that
expression accounts for an otherwise unexplained change. The
teacher supplies both the function examples and the edit examples.
Do not add any function or operation for these particular numbers.

```mermaid
flowchart LR
 A[Learn a function on named inputs] --> B[Confirm on new evidence]
 B --> C[Find the agent's live unary operators]
 D[Show edits with different numerical results] --> E[Locate one unexplained changing field]
 C --> F[Require exact replay of every demonstration]
 E --> F
 F --> G[Check other fields and protected examples]
 G --> H[Evaluate the candidate operators on an unseen input]
 H --> I{Do all answers agree}
 I -->|Yes| J[Read the output back and show a preview]
 I -->|No| K[Withhold and show the disagreement]
 L[Withdraw or change an earlier lesson] --> C
```

1. First try the ordinary binding lesson. For the new use, require
   aligned layouts, one changed field and distinct demonstrated
   inputs and outputs. Preserve every other field. Restrict text
   to canonical decimal integers. Preserve the distinction between
   an integer and its spelling. Check intermediate values as well
   as the answer.
2. Verify ownership, confirmation, current examples and the
   actual program, including dependencies, across save and load.
   Changing any of these can change which operators fit. A new
   competing lesson can invalidate a confident prediction. Surface
   that disagreement and keep past requests auditable.
3. Check a numeric record outside programming, then Python,
   JavaScript and Rust source as text. Try a fresh file and an
   unrelated one. Withhold on unsupported inputs, contradictory
   or withdrawn evidence and arithmetic outside the allowed range.
4. Replay changes in the five sibling histories separately. Count
   teaching, already inspected data and all wrong suggestions.
   Compare with an ordinary constant replacement and a fixed
   difference when appropriate. Do not count a verified synthetic
   example as a successful library ticket.
