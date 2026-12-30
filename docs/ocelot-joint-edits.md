# Two changes that need each other

30 December 2026. Start at `dfc741e1`.

[The caller question](ocelot-unmeasured-calls.md#results) identified
a price guarantee that a test suite might omit. Suppose the
reviewer confirms that partners should still pay the basic price
when rush charges change. Raising the rush price breaks the
partner test. Redirecting partners to the basic price first
improves no result. The [sequence](ocelot-edit-order.md) stops
in either order.

In a first probe, two examples of changing calls in expression
statements did not authorize changing a return statement.
Replacing one example with a return provided that context.
Both edits were available, but neither made safe progress.

[Towards Interaction-Aware Validation Oracles](https://omarbat92.github.io/omar-website/Confpapers/ICSME_2025-2.pdf)
examines why interactions can mislead validation of partial repairs.
[SiblingRepair](https://arxiv.org/abs/2605.06209) considers simultaneous
and iterative repair, while [CascadeFix](https://aclanthology.org/2026.findings-acl.1962/)
groups related repair locations. Here a teacher gives two
instructions and identifies them as related. No model supplies
the edits, sites or verdict.

## Plan

```mermaid
flowchart TD
 A[Resolve two supplied lessons] --> B[Check individual placements on the same parent]
 B --> C{Does either change suffice alone}
 C -->|Yes| D[Withhold the redundant pair]
 C -->|No| E[Graph requests pairs on separate lines]
 E --> F[Measure every requested pair on a copy]
 F --> G{Exactly one clean pair}
 G -->|No| H[No proposal]
 G -->|Yes| I[Recheck the evidence and run the combined file again]
 I --> J[Check earlier reviews and ask about missed callers]
```

1. Make this an explicit choice for exactly two steps. Keep
   ordinary sequences and postponement separate. Give both
   lessons the original source and the same tests. Permit no
   intermediate previews. Keep a record of individual effects,
   including regressions.
2. Combine one placement of each lesson. Restrict this first
   experiment to changes on disjoint runs of original lines.
   Ask for at most ten placements per lesson and 100 pairs.
   Reject ambiguous, redundant and unsupported combinations.
   Never combine success counts or infer a result without testing
   the entire version.
3. Keep selection, uniqueness and previous failed reviews in
   graph rules. Recheck lessons, suite, source and selected
   version at confirmation. Test overlap, changing evidence,
   missing rules and saved feedback with the steps reversed.
4. Compare the two ordinary orders, permission to retry blocked
   steps and the joint experiment on all six price layouts with
   different orders of the instructions. Include a separate
   exercise with a different shape and an independent check.
   Report the expected proposal and whether supplied evidence
   can make a wrong answer look unique.

## Results

At `a983eef4` the [graph](../scripts/practice_joint.py) checks
each available single edit and requests actual combinations of
disjoint original line ranges. The [renderer](../domains/practice_joint.py)
retains the corresponding text fragments during the preview.
Only the graph can select a pair. The checked change needs
another run on the exact combined file. A later failed review
of the same edits follows either presentation order.

[Recorded trials](../evaluation/reports/ocelot_native_20261229/joint-changes.json)
used two already taught phrases. Each row counts six Python
layouts times two instruction orders. We supplied the tests and
four teaching edits, with no line or column hints.

| Problem and mode | Previews | Passed extra checks | Suite runs during search |
| --- | ---: | ---: | ---: |
| Protect partner, strict order | 0/12 | No previews | 36 |
| Protect partner, retry after progress | 0/12 | No previews | 72 |
| Protect partner, check together | 12/12 | 12/12 | 96 |
| Omit the reseller check, together | 12/12 | **0/12** | 132 |
| Include both guarantees, together | 0/12 | No previews | 120 |
| Two indistinguishable callers, together | 0/12 | No previews | 120 |

The [first review](../evaluation/reports/ocelot_native_20261229/joint-changes-first.json)
at `9974648f` reused another task's requirement that the heavy
freight price increase to eight. None of the 12 intended proposals
met it. The planned file, examples and instructions had kept that
price at seven. We repeated the comparison with the independent
review checking both freight prices stayed at seven. The proposals
matched the same planned files both times. No selection rule
changed between reviews.

Omitting the reseller guarantee let a uniquely passing pair
break another caller. All 12 previews included a [question about
the missing call](ocelot-unmeasured-calls.md). Adding the
guarantee required changing two calls as well as a price, beyond
the two-placement limit. Checking only the cheaper of the two
callers made two different changes equally good. The graph
withheld all of these ambiguous results.

In the [follow-up](ocelot-combining-partial-edits.md#results-after-combining-the-placements)
two failed pairs pointed to a third placement. With both guarantees
Ocelot then proposed the right change in all twelve trials. The
missing guarantee and tied alternatives gave the same results.

### Studio movement

Start at `d95aa38a` with two of the [five Studio lessons](ocelot-checked-sequences.md#results).
Give the graph four tests of the first press and idle, same-owner
and other-owner movement. Withhold the intermediate check on
storing the pointer ID. Both orders stalled, after 29 and two
runs respectively. Retrying needed 31 runs in each order and
neither produced a proposal. Checking together tried seven
combinations. Both orders found the same edits at lines 901 and
908 in **18 runs** each. The original lacked both the stored
ID and the check for which pointer owned the drag.

The two changes passed the five movement checks including the
withheld one. Five further pointer IDs also passed a different
movement exercise after all five failed on the parent. The
full suite still had six failures involving another press,
cancellation, release and lost capture. No claim about the whole
issue follows from the movement result.

## Try a joint change

From the [practice environment](ocelot-coding-ability.md#learn-from-a-working-edit)
on Linux with Bubblewrap, use trusted local code only.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
mkdir "$work/repo"
python - "$work" <<'PY'
from pathlib import Path
import json, sys
from evaluation.repository_coding.joint_changes import GOALS, STEPS, teach
from evaluation.repository_coding.price_sequences import suite

work = Path(sys.argv[1])
teach(work)
(work / "steps.json").write_text(json.dumps(STEPS))
(work / "repo/fees.py").write_text(
    "def basic(): return 3\n"
    "def rush(): return 3\n"
    "def partner(): return rush()\n"
)
suite(work / "test_charges.py", GOALS)
PY
python -m scripts.ocelot_code --root "$work/repo" --file fees.py \
  --load-session "$work/prices" --save-session "$work/result" \
  --sequence-edits "$work/steps.json" --check-together \
  --test-edits "$work/test_charges.py" --explain
```

Expect `rush()` to return six and `partner()` to call `basic()`
in the preview. The file stays unchanged. The teacher supplied
`swap 3 for 6` and `call basic for rush`. The approved calls
were illustrated on other functions and the numbers in the
examples were different. The [teaching script](../evaluation/repository_coding/joint_changes.py)
shows each demonstration.

Use `--json` to see each measured combination and the selected source
ranges. These use one-based start lines and exclusive stops in
the original file. The placements have no execution order.
If two failed attempts share an edit and have complementary results,
the graph can [try one step twice](ocelot-combining-partial-edits.md#try-a-repeated-step).
Use `together=True` on `WorldAdapter.preview_edit_sequence`
for an equivalent request with your own trusted checker. Both
edits need to be available in the parent. For a later edit that
only becomes possible after the first, use the [sequence mode](ocelot-edit-order.md).
The maximum here is 123 suite calls, including two parent runs,
20 individual placements, 100 combinations and the confirmation.

The [tests](../tests/test_practice_joint_migrated.py) include
withdrawn evidence, opposing presentation orders, loss of a
required graph rule and a changed losing trial. To repeat with
a trusted Studio checkout and Node, run

```bash
python -m evaluation.repository_coding.joint_changes ../ozmastudio "$work/joint.json"
```
