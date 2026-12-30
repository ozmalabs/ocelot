# Which statement tells us where to insert code?

30 December 2026, starting at `5d4f8566`. In [the version
exercise](ocelot-select-by-checks.md#checking-a-proposed-second-example)
Ocelot left eleven failures. Five refer to the VM module. Take
only `scripts/qemu_vm_lifecycle.py` at the parent of OzmaOS
`fdcdb357`. Can a teacher demonstrate the other five insertions
in smaller files and recover the entire module? Grade the file
and run the upstream unit tests. Do not start QEMU or edit the
sibling checkout.

[Getafix](https://software-lab.org/publications/oopsla2019_Getafix.pdf)
retains surrounding syntax when generalising changes.
[Blue-Pencil](https://www.microsoft.com/en-us/research/publication/on-the-fly-synthesis-of-edit-suggestions/)
considers edits at several levels and can suggest a useful part
of a larger change. Ocelot can already learn a [change inside a
body](ocelot-contained-edits.md). Here the missing ability is to
learn **which neighbour stays the same** when the teacher inserts
one more statement.

## First attempts

The teacher saw the commit and supplied each addition literally,
its syntax unit and two small examples. We used `--within` and no
target sites in the first pass. The separate editor was hidden.

| Lesson | Observation on the parent |
| --- | --- |
| Module setting | `need_complete_sequence` with a final newline. Without it the graph learned a change but found no site. |
| Set of report fields | Located the field before `qemu_version`. |
| Launch list | Missing context. Showing both examples inside a `with` statement exposed the right list. |
| Report dictionary | Located the key before `qemu_version`. |
| Validation | Located the event check. |

For the setting, insert an environment lookup after
`QUALIFICATION = "none"` in two files. The next statements are
`STOP = alpha` and `STOP = beta`. A final newline belongs to the
module but it has no terminal node. The observation omitted the
module's closing boundary. Without a newline, the graph kept
`STOP = …` and everything needed to insert before that statement.
The VM file instead continues with a list. Both whole module
representations (children and terminals) missed it too.

## Plan

```mermaid
flowchart TD
 A[Expose complete syntax including a trailing gap] --> B[Repeat both demonstrations]
 B --> C[Compare the whole neighbours before and after the addition]
 C --> D[Try a stable preceding neighbour when the next varies]
 D --> E[Recheck the same fields and groups on both sides]
 E --> F[Try new surroundings and remove evidence]
 F --> G[Compose six reviewed lessons on the VM module]
 G --> H[Apply the patch and grade against the pinned history]
```

Preserve the following neighbour when it stays fixed. With one
observation, conflicting additions, multiple occurrences or broken
group boundaries, do not infer a new location from agreement.
Use the ordinary graph and parser. Exercise non-code records,
another grammar, repeated application, unrelated settings,
partial edits and restart. Report what the teacher has to supply
and which tests actually detect the changes.

## VM result

The [two replays](../evaluation/repository_coding/vm_changes.py)
start from the same historical Python file. Both produced exactly
the file in `fdcdb357`. The six edits change the version, load a
setting, extend the field set, pass a launch argument, record the
value and validate it. The teacher has read the entire change.
The examples already contain the new logic. These runs establish
placement and composition under instruction.

| Replay | Demonstrations | Supplied locations | Answers of `use` | Checks supplied during editing |
| --- | ---: | ---: | ---: | ---: |
| Guided | 11 | 5 | 4 | 0 |
| Checked | 7 | 0 | 5 | 6 |

Each run uses a kernel version edit as the first example. For the
module setting both runs use two demonstrations with `import os`.
For each remaining insertion the checked run replaces two
demonstrations and a location with a single demonstration, a
review of the proposed change and a check. The checks accumulate.
All earlier passes have to survive. We used fresh CLI processes,
reloaded the session and applied each patch with Git. We did not
run QEMU. Two supplied checks inspect the construction of the
argument list and the report dictionary.

The [grading results](../evaluation/reports/ocelot_native_20261229/vm-changes.json)
include one control per edit. The six upstream VM tests went from
**one pass to six** at the field set step. Only removal of that
step broke an upstream test. Each of the other five omissions
survived. The six supplied checks detected all six omissions.
Those checks were written for this known task. No independent
estimate of developer time saved follows from this result.

## What changed

A terminal observation now includes the exact document boundary
even with a final newline. A module observation also includes its
Python bindings. The [graph](../scripts/gen_binding_transfer_seed.py)
compares complete syntax on each side of an insertion, trying
both directions for the unchanged separator. It can use the
preceding child when that whole child and its extension stay
constant and the next child varies. An unchanged next child
keeps the previous interpretation. Ordinary copying from a
neighbour retains priority.

A follow-up trial with one demonstration per remaining insertion
initially found fifteen matching strings in the field set. One
matched exactly. A single intact copy across the input now warrants
a question. It must satisfy the group and binding checks. Only
`use` on that question can teach it. A weaker resemblance at a
different site cannot count as confirmation.

[Controls](../tests/test_practice_context_migrated.py) include
records outside programming, Python, JavaScript, line endings,
comments, more than one occurrence, missing examples, partial
insertions, changed bindings, a nested function and answers after
restart. A complete added sibling separated by a comment initially
caused a duplicate proposal. It now blocks the insertion. Checking
a Python module's bindings also caught a different assignment to
the new name. These tests do not cover every equivalent spelling
or every way an existing definition can be concealed.

## Repeat the exercise

Use the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises).
The [project replays](ocelot-integration-review.md#repeat-the-five-checks)
hide the separate editor. To run just the VM exercise against a
trusted local history, use

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.vm_changes ../ozmaos "$out/vm.json" --check
cmp "$out/vm.json" evaluation/reports/ocelot_native_20261229/vm-changes.json
```

## Reuse the lessons together

After teaching the six changes, restart with the saved graph,
supply just the six lesson IDs and run the same independent checks
on one file. The first trial at `13548853` chose the version change
but found no placement for the module setting and released an
empty patch. The lesson retained its boundary. The sequence did
not use it.

The next experiment has the following dependencies.

1. Recover each step's scope from its original examples in the
   graph. Reject conflicting examples. Recheck scope with the
   evidence at confirmation.
2. With that in place, test mixed scopes, persisted evidence,
   changed contexts, repeated matches and refusal without a
   partial patch. Exercise at least one case outside this history.
3. Reopen the six lessons and measure a complete checked sequence.
   Move the target and add distractors. Keep the expected file
   outside the agent's inputs.
4. If distinct checked examples support the same sequence, teach a
   name for it. Test that name on an unseen version and check
   whether missing or conflicting evidence still blocks release.

A successful replay measures reuse of instruction and context.
The demonstrations still supply the new logic and the teacher
still supplies an observer.

## From six lessons to one instruction

At `6128f3df` the [graph](../scripts/practice_sequences.py)
recovers how each lesson was demonstrated. An approved site confirms
the change without replacing the scope. Contradictory scopes or
an invalid demonstration stop the sequence before testing. The
[tests](../tests/test_practice_sequences_migrated.py) also cover
joint checks, changing the source layout and changing a lesson,
request or document during confirmation.

The [CLI replay](../evaluation/repository_coding/vm_changes.py)
starts a new process for each instruction. The six checks are the
same ones used during teaching. The `reuse` section of the
[report](../evaluation/reports/ocelot_native_20261229/vm-changes.json)
gives the inputs by digest, chosen order and tests per attempt.

| After initial teaching | Result |
| --- | --- |
| Six lesson IDs in order and the historical parent | One patch matched the complete module. No extra examples, positions or approvals. |
| The same IDs in a renamed file with a new helper | All six edits moved correctly. The helper stayed intact. |
| Name both previews `add CPU selection` and use the phrase on a third version | All six edits were correct. An extra function using the same flag, key and field name was untouched. |
| Give the IDs in reverse with `--allow-reordering` | Five unsuccessful attempts at validation were postponed. All six edits matched after 11 attempts. |
| A conflicting definition or an absent launch flag | Both attempts withheld the whole patch. |

These versions share most of their code. We also wrote a separate
dry-run recorder with the same interface and some matching fragments.
The phrase stopped at the launch list. Both examples of that change
were inside a `with` statement and the recorder used none. The
fourth step had no eligible alternative. The recorder passed only
the check of the unchanged helper.

One extra example demonstrated the list change in a plain function.
The previous name was now stale. Reissuing the six lesson IDs tested
three placements of the list edit, produced a single patch and passed
both independent checks. The new check calls the recorder and compares
its argument list and report, then calls the validator. These checks
were withheld from selection. The recorder does not run QEMU.

This exercise measures transfer of a procedure after explicit
teaching. The teacher wrote the additions, supplied the checks and
named the ordered procedure. The phrase was demonstrated verbatim.
The recorder is a constructed example and the history variants
are modifications of one file.

## Diagnosing a withheld step

At `1c38c6b7` a direct request for the launch lesson reported the
missing `with_statement`. Testing the same lesson dropped the reason.
At `d43d9440`, when no placement can be tried inside a unit, the
[graph](../scripts/practice_placements.py) retains the missing
context, multiple matches within the unit or the conflicting
binding. An existing candidate or a passing input still takes the
ordinary path. No approval or insertion is implied by a reason.

Use `--explain` alongside `--sequence-edits` or `--ask-sequence`.
In the JSON output check `steps` and the corresponding `questions`.
The lines are from the temporary version named by that step’s
`before` digest. In the recorder they are 15 and 22 after inserting
the setting. The instructor demonstrated the change in a separate
file without the shared context using `--learn-edits --within` and
`--lesson` with the list lesson ID. The instructor then reran the
step list against the untouched source. In the conflicting version,
the question names `CPU_MODEL`. Check its current meaning before
deciding whether to show a different change.

## Check before crossing to another owner

After the [owner check](ocelot-corresponding-rows.md#check-a-change-of-owner),
the same VM exercise stopped at the launch arguments at `e62b35ef`.
The demonstration put an option before one list item in one
function. The target was in a different function. The graph
identified the exact item once, along with other, weaker matches.
The exercise expected one approval and received five questions.

Requiring a location prevented four unwanted edits in the
[history comparison](ocelot-corresponding-rows.md#results-with-the-owner-check).
Keep that rule for ordinary review. An instructor who has a failing
test can supply it before deciding whether the one exact occurrence
belongs in a different owner.

1. For a single example require one intact copy across the entire
   input, matching kinds of owner and a failing check on that input.
   Show both owners and ask about the exact occurrence. Run nothing
   on altered files until the teacher agrees.
2. Reload the graph and recheck the original evidence. Require the
   same checks, suite, sources and outcomes on the unchanged parent.
   Require the approved result to pass, with all earlier passes intact.
3. Test changes to the owner, lesson, check, parent, scope and
   question. Keep a control without a failing test. Repeat the VM
   exercise including the cost of checking the question. Repeat the
   same history selection without tests.

### Results with checks on the original file

In the [new replay](../evaluation/reports/ocelot_native_20261229/vm-changes.json)
the teacher supplies the same six checks as before. On the four
single-example insertions, we now pass `--test-edits` on both
`--recall-edits ID --within` and `--answer-edit REQUEST use`.
The first command runs the current suite on the original file.
When the graph finds just one exact match for the demonstrated
neighbour, it can ask what to do there. Review the two owners and
the proposal. The test says something needs fixing. It cannot say
the new function should behave like the old one.

The second command repeats the check on the original. A change to
the suite, source, failures, question or lesson invalidates the
approval. A failed proposal gets no saved session. Answering
`keep` requires no execution of the proposed change.

The six patches, omission controls, upstream checks and reuse
results matched the earlier exercise. We still needed seven
demonstrations and five approvals without giving any locations.
The six editing steps took **16 suite runs**, up from twelve.
Each step tested the original and a proposed file. The questions
cost the four additional runs. These counts exclude grading and
subsequent reuse.

[Tests](../tests/test_practice_units_migrated.py) include a case
in which a change fixes one assertion but breaks a control. The
CLI discards that confirmation. Several copies, a changed argument
and a change from a function to a class also prevent this route
to an approval.

Without trusted checks the 658 [history replays](ocelot-corresponding-rows.md#results-with-the-owner-check)
at `cfdc9f4c` produced byte-identical responses to `4b98ce41` in
both partitions. We supplied no new location hints.
