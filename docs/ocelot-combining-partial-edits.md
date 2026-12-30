# Can two failed changes justify trying a third site?

30 December 2026. Starting point `cfdc9f4c`.

A rush price must rise while two callers keep paying the basic
rate. The [original experiment](ocelot-joint-edits.md#results)
found no solution when both guarantees were explicit. Without
the second guarantee the proposed patch passed the supplied tests
and broke the reseller price.

In the first layout, asking for both guarantees gives four pairs.
Two fail the price check. Of the two that fix it, one fails only
the partner check and the other fails only the reseller check.
They share the price edit. This is a reason to try another
combination. Whether it works still needs a measurement.

## Research and plan

[EvolRepair](https://arxiv.org/abs/2604.02134) studies grouping
repairs by behaviour and combining complementary evidence in a
language model system. We can use the names of failed tests on
versions the graph already requested. No model is involved here.
[Research on indivisible multi-location bugs](https://qixin5.github.io/files/pdf/research/fse24detecting.pdf)
also raises a question about what a successful combined change
establishes. Did its parts actually need each other? Test the
strict subsets on the same source under the same requirements.

```mermaid
flowchart TD
 A[Teach two edits] --> B[Observe single placements]
 B --> C[Test disjoint pairs on the original]
 C -->|Passing pair| D[Keep the existing result or ambiguity]
 C -->|All failed| E[Compare the failure sets of pairs with one common site]
 E -->|Missing evidence or insufficient budget| F[Withhold]
 E --> G[Test the two remaining sites without the common change]
 E --> H[Test the three together]
 G --> I[Require one complete solution and no passing subset]
 H --> I
 I --> J[Repeat the exact version and recheck every observation]
 J --> K[Check independent behaviour and saved feedback]
```

* Keep both lessons, the ordinary two-step commands and the
  existing limit of ten sites per lesson. Budget at most 100
  combinations in total. Avoid partial comparisons at the limit.
* Require a shared placement, three disjoint source ranges and
  two partial results. Each must fix an original failure. Their
  remaining failures must be nonempty and disjoint. An unchanged
  failure, a tied choice or a passing smaller change gives no
  reason to widen the proposal.
* The graph chooses what to measure and what to confirm. The
  adapter copies only the requested source ranges and returns
  the test observations. Test changed inputs, missing or altered
  evidence, interrupted confirmation, reverse order, removed rules
  and contrary feedback after restart.
* Repeat the six price layouts and both orders with the old tests,
  the missing guarantee and the two guarantees. Compare explicit
  and learned requests. Record the extra work and any losses.
  Investigate a separate example from sibling history and keep
  instruction, task exposure and independent checks distinct.

## SDK exercise chosen after inspecting the history

We searched the last 2,000 first-parent commits per project at
[the same tips](ocelot-review-continuation-prompt.md#resume).
We used the [worked example filters](../evaluation/repository_coding/transfer/worked_inputs.py)
with three replaced lines, allowing adjacent changes and previous
exposure. We found eleven Python or JavaScript files. Inspection
identified one especially useful case. In SDK commit `3355b08c`
a caller can supply the text of a limit error. The layout module
changes one function signature and two uses of the original text.
Two other occurrences must remain untouched. This file was in the
[earlier sample](../evaluation/reports/ocelot_native_20261229/grade.json).
We know the intended result and will supply the demonstrations.

At `cfdc9f4c`, using `--within` on parameter lists and calls
gave `need_complete_sequence` and `need_grouped_record`. Teaching
the complete parameter list worked for the first lesson. For the
second, replacing a quoted message with a variable changes its
syntax kind. With the reader temporarily exposing both kinds,
two top-level examples still left the uses in functions for
review. Putting the examples in functions gave two proposals
and a question about the remaining two sites.

1. Let the instructor name alternative syntax kinds in one
   observation. Preserve the language, each kind, its surroundings,
   positions, and the exact bytes outside the selection. The
   parser must reread every proposed change. The graph learns the
   correspondence and decides which sites qualify.
2. Teach two small examples of each change. Reload the agent
   and try both orders with the two lessons alone. Give one
   check for each path through the function and retain the
   original behaviour as a control. Withhold each requirement
   in turn. Record the results **before** extending the graph.
3. Repeat the same protocol with the new rules. Compare exact
   module bytes, separate inputs and project tests. Also grade
   the parent and partial changes so a passing test cannot stand
   in for the repair. Other files in the commit remain outside
   this exercise.

### Before combining the placements

At `cc9de5ab` the [two lessons](../evaluation/repository_coding/checked_limit.py)
were learned from four small functions, two per lesson. We used
`--unit 'parameters/*'` for the signature and
`--unit 'string|identifier'` for the message. The second lesson
indicated two sites and asked about two others. After a restart
we supplied both lessons, their order and the tests. No site
addresses were supplied.

The [first run](../evaluation/reports/ocelot_native_20261229/limit-before.json)
used the parent package for selection. Each order tried three
single changes and two pairs plus the two parent runs. With
both requirements the graph withheld the proposal. With one
requirement removed it offered a pair that passed the remaining
checks. Each missed one of two error paths.

For grading we applied each proposal with Git. Five separate
checks exercise other inputs, including calls with the keyword.
The project tests used four SDK modules from the later revision
with the rest of that revision present. Thus they include the
caller changes the agent did not make.

| Layout module | Other inputs passed | Project tests passed |
| --- | ---: | ---: |
| Original | 1/5 | 20/22 |
| Length path and signature only | 3/5 | 21/22 |
| Count path and signature only | 4/5 | 21/22 |
| Committed module | 5/5 | 22/22 |

## Results after combining the placements

At `60c0b6f2` both orders produced the [exact SDK module](../evaluation/reports/ocelot_native_20261229/limit-message.json).
Each used ten suite runs. The first seven were the same kinds of
measurements as before. The eighth tried the two changed messages
without the new parameter. That failed. The last two tried and
confirmed all three changes. This version passed all five other
inputs and 22 project checks. The two unrelated strings stayed
unchanged. The graph had no information about the changes needed
in the other files of the commit.

The extra request comes from [graph rules](../scripts/practice_joint.py).
They identify which original failure each pair cleared and which
failures remain. The [adapter](../domains/practice_joint.py) renders
the requested ranges and returns named results. If a smaller version
passes, the graph has no evidence to request that larger change.
Neither approving a subset nor passing all of these checks establishes
that other clients still work.

| Requirement | Before, extra checks passed | After, extra checks passed | Suite runs before → after |
| --- | ---: | ---: | ---: |
| One protected caller | 12/12 | 12/12 | 96 → 96 |
| Second caller omitted | 0/12 | 0/12 | 132 → 132 |
| Both protected | No previews | 12/12 | 120 → 156 |
| Two tied alternatives | No previews | No previews | 120 → 120 |

The [pricing trials](../evaluation/reports/ocelot_native_20261229/joint-followup.json)
repeat the [original comparison](ocelot-joint-edits.md#results)
in six layouts and two orders. Each of the twelve trials with a missing
requirement still led to a wrong patch and a question about the
untested caller. In both Studio movement trials, the proposals,
counts and independent results were identical to the first run.

We also [reloaded a taught phrase](../evaluation/reports/ocelot_native_20261229/learned-followup.json)
and changed names and amounts. On six inputs with both requirements
the phrase and the explicit steps recovered the same six expected
files, using 78 suite runs in each condition. Without the second
requirement both failed all six extra reviews. A session with the
individual edits and no teaching of the phrase requested instruction
in all 18 cases. In Studio the same phrase as in the earlier study
still recovered the same five steps and took 79 suite runs. The
browser outcomes matched. The unit run had 145 passes and one skip.

## Try a repeated step

Run the [single instruction example](ocelot-learned-sequences.md#try-a-single-instruction)
in a fresh session first. Keep the same shell, files and learned
phrase. Add a second caller and say what it must return.

```bash
printf '%s\n' 'def reseller(): return quick()' >>"$work/repo/fees.py"
python - "$work" <<'PY'
from pathlib import Path
import sys
from evaluation.repository_coding.price_sequences import suite

suite(Path(sys.argv[1]) / "test_fees.py",
      ("quick() == 12", "basefee() == 7", "partner() == 7", "reseller() == 7"))
PY
python -m scripts.ocelot_code --root "$work/repo" --file fees.py \
  --load-session "$work/learned" --test-edits "$work/test_fees.py" \
  --ask-edit "raise quick from 7 to 12 keeping basefee" --explain
```

Expect a proposed price change and two redirects to `basefee`.
The explanation names the two incomplete attempts. With `--json`,
`joint.repeat.step` is the zero-based step index. Each digest in
`joint.repeat.basis` refers to a row in `joint.tested`. The two
other placements without the shared edit are tested too.

A saved graph includes the rules that were loaded when it was
created. Use a fresh training session to try the new rules.
[The tests](../tests/test_practice_joint_migrated.py) cover both
lesson orders, changed evidence, prior rejections after a restart,
overlap, the comparison budget and loss of a rule. This procedure
needs both lessons on the original, separate lines and informative
checks. It can try one additional placement of one lesson. It
cannot chain arbitrary edits or supply a missing requirement.

To repeat the SDK exercise with a trusted checkout, use

```bash
python -m evaluation.repository_coding.checked_limit ../ozma-sdk "$work/limit.json" --check
```
