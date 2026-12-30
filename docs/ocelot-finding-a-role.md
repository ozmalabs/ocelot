# Finding the changed field inside a declaration

31 December 2026. [Teach by declaration name](ocelot-teaching-from-history.md)
at `e12e757f` pairs complete declarations. A new difficulty arises
when the same role changes in different surroundings. Replacing
`normalize` with `detox` in a call with one argument and `adjust`
with `scale` in a call with three produced `inconsistent_layout`.
Supplying `call.function` by hand allowed the existing learner to
use both. It asked about a new context when called inside an
assignment. Can the graph discover that role in the history?

## Plan

```mermaid
flowchart TD
 A[Name two changes in complete commits] --> B[Select corresponding declarations]
 B --> C[Observe ranges and parent fields]
 C --> D[Use the instruction to propose changed fields]
 D --> E[Require identical remaining source and a unique role]
 E --> F[Teach the ordinary graph learner and restart]
 F --> G[Try the instruction on a third file]
 G --> H[Check untouched uses, context changes and omissions]
 I[Freeze history selection and grading] --> J[Save the original responses]
 J --> K[Compare on the same development histories]
 H --> K
 K --> L[Freeze the graph and try distinct library histories]
```

The instructor provides both spellings in an example phrase. Vary
the operation, the order of the words and the language. A syntax
role must come from the observations. Reject a second change,
several explanations or an unsupported reading. Never apply a
change while learning the examples.

## Historical comparison

Use the bounded [five-project history](../evaluation/repository_coding/syntax_units.py)
and the existing size, content and path exclusions. Consider Python
and JavaScript source. Enumerate uniquely named top-level functions
with a single changed grammar field. Require the entire remaining
function to match byte for byte. Both spellings must be different
nonempty words of at most 64 bytes and at least one must contain a
letter. Exclude changes to the function's own name. Take at most
one change per commit and one per distinct pair of function bodies
in the fixed history order. Report all choices, including groups
too small to test.

Group by language and role. For each group take the first two
examples in order with distinct old and new words and distinct file
snapshots. Do not fit examples to a particular target. Hold the
remaining changes out, excluding shared commits or parent snapshots.
Record any exposed words. Deliver the original entire file and the
phrase `change OLD into NEW`. Report the first response and a
separate replay with the location. Compare both with changing every
literal occurrence and with leaving the input alone. Score the
requested change in isolation and the entire historical file. Check
for additional edits on completed files. Never run code from these
inputs.

Compare the previous named teaching and automatic discovery on the
same changes. The [sixteen library histories](ocelot-learning-argument-placement.md#additional-library-check)
are reserved until the teaching, graph and grader are committed.
Use the same sampling procedure on their production files. Exclude
revisions and parents already cited at `e12e757f`. The repositories
are familiar and the actual changes might overlap. The teacher
supplies the language by filename, both spellings in order, and the
lesson group. This measures supervised role transfer. It does not
measure independent repair or understanding of the reason for an edit.

## Additional teaching after a compiler refusal

Do not change the first answers. In six library groups an example
did not pass the Python compiler check. Keep the check. For a
separate assisted replay, let the teacher supply the first two
changes from the five development projects in the same role when
available. This replaces two failed teaching groups, `call.function`
and `call.arguments`, covering 45 and nine requests. Keep the
other 44 requests and their original teaching. The teacher knows
the failed groups and the roles. None of the 98 target files or
their changes will be reused for teaching. Use the same scorer and
repeat with the teaching order reversed.
