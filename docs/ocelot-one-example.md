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
