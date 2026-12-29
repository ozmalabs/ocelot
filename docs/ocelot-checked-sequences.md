# One test suite for a sequence of learned changes

30 December 2026. Start at `5efd0bc3`.

[The last Studio run](ocelot-studio-without-positions.md#result)
required the teacher to choose which steps to check and which
outcomes to expect at each. Can we give Ocelot an ordered list
of lessons and the final tests once, then get one proposal?

[Foundations and Challenges of Multi-Fault Program Repair](https://omarbat92.github.io/omar-website/Confpapers/MFAPR.pdf)
separates evidence for a partial change from validation of the
combination. [MultiFixer](https://arxiv.org/abs/2607.26591)
also treats coordination and ordering as problems in their own
right. We supply the order here. [Beyond Fail-to-Pass](https://arxiv.org/abs/2607.19843)
describes how a weak reproduction test can agree with an incorrect
fix. We will test how much the suite misses by removing changes
and running separate checks. These studies motivate the questions.
Their benchmark results are not estimates for Ocelot.

## Plan

```mermaid
flowchart TD
 A[Supply one file, ordered lessons and a trusted suite] --> B[Read the current version]
 B --> C[Graph requests supported single edits]
 C --> D{Any complete fix}
 D -->|No| E[Compare the singles and all pairs]
 D -->|Yes| F[Look for a unique smallest winner]
 E --> F
 F -->|No| G[Withhold the entire proposal]
 F -->|Yes| H[Verify version, evidence and effects]
 H -->|Another lesson| B
 H -->|End| I[Run the suite on the combined file again]
 I -->|Anything missing, failing or stale| G
 I -->|All pass| J[One preview against the original file]
```

1. Reuse the graph's current placement requests, receipts and
   counterexamples. Keep the ordinary one-step preview unchanged.
   For each step discard regressions and changes with no gain.
   Require one candidate to cover **all** gains made by any
   surviving candidate at that step. Prefer a single edit when
   it covers the same checks as a pair. Refuse ties or incompatible
   improvements. A partial result must never be offered for application.
2. Keep one suite and the same names throughout. Recheck the actual
   intermediate bytes, outcomes, lesson evidence and links between
   steps. Prevent a failed sequence from turning its partial progress
   into a permanent rejection of an intermediate change.
3. Test reloading, ties, different subsets of failed checks, tests
   that change mid-run, withdrawn demonstrations and missing rules.
   Include plain and instructed lessons. Offer an explicit CLI path
   using disposable Python tests. Keep ordinary previews passive.
4. Reuse the 15 Studio checks from the first step onward. Give five
   lessons in the previous order. In a probe, two examples combining
   the event parameter with registration for capture loss produced
   a single proposal. Use this joint lesson because the parameter
   alone has no observable benefit until the guards use it.
   Retain that split as a negative control. Preserve the known file
   and the browser checks for grading. No position hints.
5. Separately measure interaction on fresh small programs. Include
   changes that require a pair and a later step, a wrong order,
   competing answers, an unmeasured regression and an incomplete
   final suite. Count checks, instructions, withheld proposals and
   errors. These are controlled exercises on an inspected history,
   with no claim about independent issue solving.

## Results

With the graph at `2ebdccc1` the
[Studio exercise](../evaluation/repository_coding/checked_sequence.py)
reproduced the previous working proposal using the same 15 checks
throughout. The teacher supplied the order of five lessons and
ten demonstrations. Two further examples each of the separate
parameter and registration edits were in the same session for
the split control. The graph received the requested lesson IDs.
It received neither positions nor the intended file.

| Step | Versions tried | Failures before | Failures after |
| --- | ---: | ---: | ---: |
| Store the pointer ID | 1 | 8 | 7 |
| Restrict movement | 28 | 7 | 6 |
| Accept cancellation and register for capture loss | 1 | 6 | 4 |
| Ignore a second press | 28 | 4 | 3 |
| Restrict cancellation and release | 15 | 3 | 0 |

Including the five initial measurements and one final confirmation,
the graph requested **79 runs**. It preserved seven checks from
the start. Applying the one patch with Git produced the same bytes
as the earlier seven-change proposal. Three defensive checks still
differ from the inspected commit. The browser checks in normal
and WebGL modes, the second press control and 141 unit tests
passed. Five unit tests were skipped. Removing any one of seven
changes broke the event suite. See the [recorded controls](../evaluation/reports/ocelot_native_20261229/checked-sequence.json).

The split sequence stopped after 33 runs. Changing the parameter
alone made no observable improvement. Putting movement first
stopped after 29 runs. Omitting the final pair stopped after
62 runs. None produced a partial patch. The initial observer
had treated an updated movement condition as an added guard.
Correcting the observer to distinguish a replacement from an
insertion made it possible to run the experiment. The learner
and the tests stayed the same. In a [comparison of all 120
orders](ocelot-edit-order.md#results), letting the graph retry
blocked steps helped 65 additional orders finish.

### What weak evidence misses

In [54 controlled Python exercises](../evaluation/reports/ocelot_native_20261229/price-sequences.json),
we varied the positions of four functions six ways. Two previously
taught phrases supplied both substitutions. Every case started
from the same saved lesson. Each measurement ran actual unittests
in a disposable environment.

| Condition | Returned a patch | Passed review |
| --- | ---: | ---: |
| Two independent changes | 6/6 | 6/6 |
| Only a pair helps on the first step | 6/6 | 6/6 |
| Second change depends on the first | 6/6 | 6/6 |
| Same instructions in the opposite order | 0/6 | No proposal |
| Two equally good choices | 0/6 | No proposal |
| Two incompatible gains | 0/6 | No proposal |
| A failure remains | 0/6 | No proposal |
| Omit a caller's price guarantee | 6/6 | **0/6** |
| Include that guarantee from the start | 0/6 | No proposal |

The omitted check matters. `partner()` calls `rush()`. Raising
the rush fee raised the partner fee too. All six patches changed
exactly the planned lines and passed every visible test. All six
failed the extra test. In the other positive cases the review
runs repeat the same assertions on the applied patch. These
are [generated programs](../evaluation/repository_coding/price_sequences.py),
not independent library issues.

## Try two instructions

From Ocelot on Linux with `bwrap` and the
[practice environment](ocelot-coding-ability.md#learn-from-a-working-edit),
teach a phrase using two edits. Use only trusted sources and tests.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
mkdir "$work/repo"
python - "$work/taught" <<'PY'
from contextlib import closing
import sys
from substrate.world_adapter import WorldAdapter
with closing(WorldAdapter(seeds=())) as agent:
    shown = agent.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n",
                                        unit="integer", instruction="swap 1 for 4")
    agent.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                instruction="swap 2 for 5", lesson_id=shown["lesson_ids"][0])
    agent.save(sys.argv[1])
PY
cat > "$work/repo/fees.py" <<'PY'
def rush(): return 3
def basic(): return 3
def heavy(): return 7
def light(): return 7
PY
cat > "$work/test_fees.py" <<'PY'
import fees
import unittest

class Prices(unittest.TestCase):
    def test_rush(self): self.assertEqual(fees.rush(), 6)
    def test_basic(self): self.assertEqual(fees.basic(), 3)
    def test_heavy(self): self.assertEqual(fees.heavy(), 8)
    def test_light(self): self.assertEqual(fees.light(), 7)
PY
echo '["swap 3 for 6", "swap 7 for 8"]' > "$work/steps.json"
python -m scripts.ocelot_code --root "$work/repo" --file fees.py \
    --load-session "$work/taught" --save-session "$work/checked" \
    --sequence-edits "$work/steps.json" --test-edits "$work/test_fees.py" --explain
```

Expect one preview changing `rush` and `heavy` only. The file
stays unchanged. Add `--json` for each step's sites and the names
of failed checks. A step may also be an object with `lesson_id`
and, for a described lesson, `instruction`. An explicit ID
resolves an ambiguous phrase. Two to eight steps are allowed.
The limit is 55 trials and one original measurement per step,
then one confirmation, up to 449 runs in the given order. For
[optional reordering](ocelot-edit-order.md#try-changing-the-order)
the bound rises to 2,017. For one step see
[testing placements](ocelot-select-by-checks.md#try-a-trusted-suite).
If neither step can make progress on its own, [check two
changes together](ocelot-joint-edits.md#try-a-joint-change).

The [rules](../scripts/practice_sequences.py) decide when to
measure, withhold and confirm. The [adapter](../domains/practice_sequence.py)
returns the observations from the trusted checker. The session
retains the sequence, its individual requests and the confirmation.
The agent offers no guarantee for behaviour omitted from the suite.
For direct calls within the same Python file, [check for missing
observations](ocelot-unmeasured-calls.md#use-the-question).

## Reproduce

Use the [trusted browser environment](ocelot-select-by-checks.md#replay)
for Studio. The Python comparison needs Linux with `bwrap`.

```bash
python -m evaluation.repository_coding.checked_sequence \
    ../ozmastudio "$work/checked-sequence.json" --browser
python -m evaluation.repository_coding.price_sequences "$work/price-sequences.json"
```

[Submit a separate review of the whole proposal](ocelot-sequence-review.md#results)
to preserve a counterexample across sessions.
