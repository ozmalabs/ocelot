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

## Which changes count?

Freeze the first graph at `cf0d4ff6`. Eight source and CLI checks
cover examples, questions, repeated use, different files and
restarts. There is an important limit to arithmetic as an edit.
Calling the same operator twice can change a program twice. Without
a selected target the graph asks before applying a calculation to
an earlier result in the same file. Match on the record and path
so moving the line does not authorise repeating the change.

The inventory uses the same five tips, 2,000 first parents and
file exclusions as the [comparison study](ocelot-measured-comparisons.md).
Of 2,363 aligned pairs available across Python, JavaScript and Rust,
64 changed just one canonical decimal integer token. Five revisions
had three or more such changes, with at least two distinct inputs
and two distinct results. Three of the five have a constant difference.
The two Ozagia revisions include assertions seen earlier.

* Before looking at the individual pairs, fix the teaching order by
  inventory position then source line. Show the first change and
  the first later change with both a different input and a different
  output. Use full lines. Review all remaining sites and count any
  additional changes separately. Report how many new inputs were
  available. Include a run without any prior function lesson.
* Independently teach four functions from integer examples, adding
  one, subtracting one, doubling and squaring. Confirm each with new
  inputs. Compare to copying the first output or applying the first
  difference at the known positions. These two controls receive
  addresses. Also run the agent with addresses.
* Separately teach a comparison from one example in each of the
  two familiar Ozagia revisions. Take the earliest from the earlier
  revision and the last from the later one. Try the three remaining
  single comparisons with and without addresses. All three answers
  have been seen during earlier studies. Report any incorrect or
  unrelated changes even when the required edit was predicted.

## First result

[Full lines at cf0d4ff6](../evaluation/reports/ocelot_native_20261229/computed-first.json)
gave **zero of 14** remaining changes, even with target lines.
Three had inputs different from both examples. Three revisions
had no common line layout. One had a matching subtraction which
did not apply to the remaining site. In the other revision no
function fit. Copying the first answer at the exact positions
would give four right and ten wrong. Repeating the first
difference would give 11 right and three wrong.

The separate comparison exercise exposes another problem.
Learning the addition led to proposals at the six remaining
assertion lines and **59 other lines**. Applying the lesson to
the SDK found the right assertion and two unintended changes.
The other Ozagia file got the wrong answer and 16 unintended
changes. The remaining comparison used a different operator
and was left alone. With addresses the two unintended batches
went away. The wrong answer remained. Teaching that a value
usually increases cannot supply the intended result for a
particular assertion.

When we supplied a token view and precise byte positions in a
follow-up, eight of 14 were correct. Seven repeated inputs.
Without the addresses there were 103 extra lines and one wrong
target. Keep this as a diagnostic for the next replay.

## Revision to try

* Separate agreement on the function from agreement on its use.
  Ask for scope when there are several live candidates in a
  document, or when the only field is the number itself.
  Explicitly selected positions must still pass ordinary checks.
  A batch of raw records has no application sites.
* Try `--unit auto`. Let the graph choose a single shared leaf
  when different values of that role change to different results
  in the same way. Require typed alignment on every input. Check
  the same operation on ordinary records with abstract role names.
  Do not hardcode language-specific token names.
* Repeat every comparison, retaining the controls, with and
  without byte addresses. Keep cases with missing scope, mixed
  results and no solution in the count.
