# Learning when a name is the declaration

30 December 2026. Start at `2337d804`. The
[complete substitution comparison](ocelot-substitution-history.md)
withheld a method rename even with its position supplied. An ordinary
identifier lesson has no evidence that it may replace a local name.
Try explicit examples with the effect visible on both sides.

[Language-Parametric Reference Synthesis](https://cbach.net/papers/reference-synthesis.html)
describes preserving what references denote through a transformation.
Here the narrower first question is whether the declaration appears
alone in the supplied material. Use the [compiler symbol tables](https://docs.python.org/3/library/symtable.html)
before and after. This cannot establish absence of dynamic uses or
callers outside those inputs.

## Plan

```mermaid
flowchart LR
 A[Show two changes of named records] --> B[Learn the relation between words and local names]
 B --> C[Require a single old spelling and an unused destination]
 C --> D[Display the name change and request approval]
 D --> E[Read the proposed record and observed scope again]
 E --> F[Recompute the question and require the predicted effect]
 F --> G[Preview one change]
```

1. Check a non-code record. Reject examples lacking a changed
   owner, a new local name or a uniform word role.
2. In Python require the original lesson, exact input and explicit
   approval. Check a second caller, an existing destination, a
   second file, a stale answer, shadowing and changed grammar.
3. Replay SDK `bd867c96` with a new lesson and both names supplied.
   Compare the entire file and changed path list. Execute the
   original and proposed test in separate runs on a copy. This is
   a guided reproduction of a known change.

## Result

In the [SDK replay](../evaluation/reports/ocelot_native_20261229/declaration-review.json)
the teacher gave two examples of changes to a
`function_definition.name`. Both method names appeared in each
instruction. After a restart the graph found the one candidate
at line 59, column 9. The teacher supplied both names again and
gave one approval after inspecting the proposed exchange. No
address was supplied. The resulting tree matched `bd867c96`.
All four tests passed on both versions. The commit changed a
test name. It provides no evidence of repairing a behavioural bug.

An existing output, an extra caller, a second spelling of the new
name, a comment and a competing declaration all stopped the
proposal. The previous substitution comparison still has one
withheld result. This replay uses a different lesson on a file
that had already been examined.

## Try it

Demonstrate `rename test_length as test_count` and then
`rename test_cost as test_total` on two different methods.
Show each as a working edit with `--learn-edits --unit function_definition.name
--describe-edit`. Save the session, then supply the same session
and lesson ID for the second edit. In a third file, load the
session and ask `--ask-edit 'rename test_open as test_lid'`.
Keep the pending session with `--save-session`. Review the
original and proposed names in `scope_options.changes`. Check
callers and dynamic uses outside the supplied files before
loading it with `--answer-edit REQUEST use`. The answer gives
one preview. It leaves the working tree alone.

The [CLI test](../tests/test_code_practice_migrated.py) repeats
this exercise with another phrase and restarts between commands.
An unrelated stock example in the
[graph tests](../tests/test_binding_transfer_migrated.py) uses
the same rule. The supplied text is read to count occurrences of
each word using `StrCount`. Only these counts are needed from
the surrounding material, even if processing pauses. Session
files still hold instruction words, examples and observed fields.
A substring in a longer name can prevent a useful proposal.

To repeat the historical check, use the
[evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises).
Inspect the pinned SDK test before opting in with `--check`.
This flag runs it twice in a temporary local clone.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.declaration_review ../ozma-sdk "$out/name.json" --check
```
