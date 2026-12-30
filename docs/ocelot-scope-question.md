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

## Result

The [graph](../scripts/practice_scope.py) compares the demonstrated
spans, fields and roles. It can ask about a pair of competing views
of the same changes. It requests the readings that start at different
addresses. The first address satisfying the learned input shape
and its equality constraints distinguishes the scopes. Missing or
reordered readings leave the tie intact. A fresh graph comparison
must recover the same question on the original snapshots before
[accepting one answer](../tests/test_practice_scope_migrated.py).
The old and new views stay connected in the saved agent.

An early test exposed a problem. Two observations of the form
`post(x, x)` became `forward(x, x)`. A compact view copied the
argument list intact and would also change `post(m, n)`.
The graph now keeps an observed equality between named inputs
when a view can explain the same examples over the same width.
It asks which input to carry when the equalities break. The test
also checks two examples in which the arguments are independent.

Using the graph at `6ebc5791` and the teacher at `b4fbe146`,
we reproduced all [135 automatic patches](../evaluation/reports/ocelot_native_20261229/scope-asked.json),
including empty ones. Ten had a scope question, all in the
constructed group with work left. The remaining 125 responses
carry forward unchanged in the [two replays](../evaluation/reports/ocelot_native_20261229/scope-answers.json).

| Constructed files | Complete | Partial | Withheld | Wrong | Correct sites | Controls changed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Before answering | 27 | 7 | 26 | 0 | 136/331 | 0/60 |
| Eight yes and two no | 33 | 11 | 16 | 0 | 214/331 | 0/60 |
| Each answer reversed | 27 | 12 | 18 | 3 | 157/331 | 0/60 |

Each expected answer produced exactly the patch obtained when a
teacher supplied the unit. That gave **six more complete files and
four more exact subsets**. All ten reversed answers selected a
different unit. Two withheld the patch, five produced correct
subsets and three went outside the requested scope. In particular,
on `3c51706` and `6d3f808` the expected answer excluded a nested
occurrence. Reversing those two choices reproduced the scope error
from the earlier all-approved comparison.

Eight other ties still cost 35 sites compared with the supplied
view. Two interpretations can cover exactly the same relevant
occurrences in this file and diverge on a later file. No question
is better than asking about an unrelated change. The historical
result was unchanged in all conditions. None of six files was
completed and all nine controls were preserved. These known
exercises give no measure of developer time or independent repair.

In a [follow-up](ocelot-choose-a-frame.md#repeat-on-the-same-files)
the graph also considered a varying field with an intact middle.
This recovered one of the six historical files.
It can now [preserve both requirements](ocelot-agree-on-scope.md)
on the eight remaining ties. That recovered the other 35 constructed
sites in the comparison with the supplied unit.

## Try the question

Use a disposable checkout with the [practice dependencies](ocelot-native-learning.md#environment-for-the-history-exercises).
From the Ocelot root in Bash, make a small Git project.

```bash
work="$(mktemp -d)"
repo="$work/project"
git init -q "$repo"
printf 'a = post(user, e)\nb = post(note, f)\nc = post(m, n)\nother(user, e)\npost(item, flag)\n' > "$repo/calls.py"
git -C "$repo" add calls.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm before
printf 'a = send(e, user)\nb = send(f, note)\nc = post(m, n)\nother(user, e)\npost(item, flag)\n' > "$repo/calls.py"
compare=(python -m scripts.ocelot_code --root "$repo" --file calls.py --learn-edits --unit auto)
"${compare[@]}" --save-session "$work/question" --json --explain > "$work/first" || test "$?" -eq 2
id=$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' < "$work/first")
"${compare[@]}" --load-session "$work/question" --scope-answer "$id" yes
"${compare[@]}" --load-session "$work/question" --scope-answer "$id" no
```

The prompt refers to line 5, byte 1. A yes previews changes to
lines 3 and 5. A no previews line 3 only. Neither path changes
line 4. The two commands load separate copies of the unanswered
session. Use `--save-session` with a **new** name on your chosen
answer to keep its lesson. A location is a question about scope,
not a request to apply the patch.

## Reproduce the study

Run from the Ocelot checkout using the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises).
Keep the private temporary directory outside version control.
The following commands show the data flow at `b4fbe146`. The
measurement also ran the submission commands in separate Linux
namespaces with the editor hidden, private temporary directories,
the fixture root masked and only the requested inputs mounted back.

```bash
out="$(mktemp -d)"
module=evaluation.repository_coding
for mode in recorded constructed; do
    python -m "$module.syntax_units" select "$out/grade/$mode" --mode "$mode"
    mkdir -p "$out/inputs/$mode"
    cp "$out/grade/$mode/"*.json "$out/inputs/$mode/"
done
python -m "$module.select_structure" submit "$out/inputs" "$out/first" --views auto
python -m "$module.select_structure" grade "$out/grade" "$out/first" "$out/first.json"
python -m "$module.scope_question" teacher "$out/grade" "$out/first" "$out/answers.json"
python -m "$module.scope_question" submit "$out/inputs" "$out/first" "$out/answers.json" "$out/second"
python -m "$module.select_structure" grade "$out/grade" "$out/second" "$out/second.json"
```

For the [three views](ocelot-select-structure.md) omit `--views auto`
on a fresh first submission. Use its grader without the scope teacher.
The first historical comparison used the driver from `622a7645` and
the second used `7d59b1b3`.
