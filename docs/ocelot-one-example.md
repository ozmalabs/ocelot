# Can one demonstration lead to a useful second question?

29 December 2026. Start at `08213793`. Two examples that differ in
the right place can teach a useful edit. Finding and typing both adds
work. In [reCode](https://www.microsoft.com/en-us/research/publication/recode-a-lightweight-find-and-replace-interaction-in-the-ide-for-transforming-code-by-example/)
a developer can start from a search and a single demonstration and
review suggested changes interactively. The [TRACE preprint](https://arxiv.org/abs/2604.12220)
distinguishes semantic choices from changes deducible from syntax.
Here the reviewer supplies intent and the existing graph works out
what to copy. No model, second editor or new runtime operation.

## Plan

```mermaid
flowchart LR
 A[Observe one edit] --> B[Find fields that survive the change]
 B --> C[Find uses with the same cue and unambiguous sources]
 C --> D[Show one possible result and the original]
 D --> E[Check membership and evidence after restart]
 E --> F[Record one positive or negative example]
 F --> G[Learn again and replay the observations]
 G --> H[Score only work the reviewer did not supply]
```

* Do not release a patch from one example. A single example cannot
  tell us which shared values are constants and which should vary.
  Only propose a question. An explicit confirmation must still pass
  the usual induction and replay checks. Preserve site selection and
  protection, including across files. Check unbound or repeated inputs,
  withdrawals, ambiguous roles and contradictions outside programming.
* On the [110 working files](ocelot-native-learning.md#first-result)
  give only the first demonstrated line. Use the [75 earlier controls](../evaluation/reports/ocelot_transfer_20261227/worked/controls.json)
  that have a single changed line. These are development files. Test
  the same question on whole arguments with the [constructed call edits](ocelot-syntax-units.md).
* Record the questions before consulting the hidden replacements.
  Allow the teacher to choose a displayed result matching the recorded
  site or keep it unchanged when that was correct. Otherwise abstain.
  Restore the agent to answer. Apply the resulting previews with Git
  and verify the exact bytes. No credit for either instructed change.
  Report the work left after the answer, errors and controls where an
  unwarranted question would waste the reviewer's time. Compare with
  unconditional literal repetition from the first line on the same
  remaining positions.

## First run on the development files

The graph at `0c60e514` offered no patches after one change.
It looked for a second address with the same field order. For
different inputs it needed a cue lost in the example and a unique
source and destination for every field that varied. The graph
offered the result of carrying those fields over. Two copies of
the same input allow a question about repeating the same response.
Reusing the demonstration's own address does not count.

A reviewer can choose `use` to add an observation and learn again
or `keep` to protect the input. A yes is evidence for the displayed
site. It can change the result at **other sites** if the graph learns
a relation and it passes replay. The graph does not count the
hypothetical question as evidence. Removing the teaching rule leaves
the answer pending. Withdrawing an example invalidates the pattern.

We saved [the questions](../evaluation/reports/ocelot_native_20261229/single-first.json)
before consulting the reference for answers. The
[results](../evaluation/reports/ocelot_native_20261229/single-answers.json)
exclude each line or call approved by the simulated reviewer.

| Development set | Files | Use / keep / abstain | Nothing left | Complete / partial / wrong | Additional sites correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Historical line edits | 110 | 16 / 11 / 1 | 7 | 3 / 0 / 0 | 26 of 239 |
| Single change controls | 75 | 0 / 5 / 0 | 75 | 0 / 0 / 0 | No edits |
| Constructed argument swaps | 120 | 116 / 0 / 0 | 57 | 52 / 6 / 0 | 312 of 335 |

The teacher approved 132 changes and the resulting patches included
all 132. Seven historical cases and 57 constructed cases needed no
more work. Two historical files were refused on input. The three
historical completions were the two successive module renames on
the same Ozma path and the repeated change of signature in Ozagia
`ba41b2fc`. That leaves **100 historical files without any additional
correct edits** among the 103 with work left.

Literal repetition of the first line got 11 right and 20 wrong
and completed two historical files. With access to the second
answer too, repeating either line and respecting the one protected
position got 11 right and 15 wrong and completed three. On the 75
controls these baselines added six and four unwanted changes
respectively. Only exact matches to the recorded files count here.
A wrong result can include correct lines. These measures say little
about the value of the patch or the reviewer's time.

The constructed tasks exercise the same argument operation on many
files. Varying as many arguments as possible in the question can
give better evidence than taking the first two distinct calls. The
positions left for grading differ from the earlier two-example run.

## Repeat

Follow the [environment setup](ocelot-native-learning.md#environment-for-the-history-exercises).
Use Ocelot at the study revision for matching question digests.
Use a directory with the five repositories as the parent.

```bash
study="$(mktemp -d)"
python -m evaluation.repository_coding.syntax_units select "$study/calls" --mode constructed
run=evaluation.repository_coding.second_example
python -m "$run" prepare "$study/one" --calls "$study/calls"
python -m "$run" ask "$study/one"
python -m "$run" answer "$study/one"
python -m "$run" grade "$study/one"
```

The first two commands that write the working files consult the
pinned histories. Only the original and working versions, path and
optional unit enter the agent. The answer step reloads a freshly
reproduced question after checking it against the first response.
The grader verifies the recorded choice and applies the patch with
Git. The two runs produced identical inputs, questions, answers and
additional edits.
