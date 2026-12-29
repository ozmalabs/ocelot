# Teaching one instruction for several edits

30 December 2026. Starting point `bcdd5228`.

A partner pays the basic fee. A reviewer has taught two kinds
of change, replacing a price and redirecting a call. Today they
must supply both instructions in full and decide [whether to
check them together](ocelot-joint-edits.md). Can they teach
`raise rush from 3 to 6 keeping basic` and then give just one
instruction with new names and amounts?

## Why test it

[DreamCoder](https://arxiv.org/abs/2006.08381) learns abstractions
from solutions and can reuse earlier ones in new combinations.
[Hierarchical Skill Evolution](https://arxiv.org/abs/2610.35616)
looks for recurring evidence across coding tasks.
[Break It Down, Pass It On](https://arxiv.org/abs/2608.20274)
reports that reusing a whole task can hurt performance, while
smaller skills transfer better in their studies. The last two
papers study language model agents. Here the graph learns the
relation between two descriptions from approved experience.
The component lessons and the new test suite each still have
work to do. We need controls for stale, incomplete and misleading
examples before treating a shorter instruction as progress.

## Plan

```mermaid
flowchart TD
 A[Teach individual edits] --> B[Check whole changes on different files]
 B --> C[Give each successful preview an instruction]
 C --> D[Find common lessons, order and word correspondences]
 D --> E[Replay all demonstrations and save the graph]
 E --> F[Ask once on another file after restart]
 F --> G[Check every new edit and the final file]
 C --> H[Change a lesson or report a failed check]
 H --> I[Require the old routine to stop]
 G --> J[Compare with spelling out every step and run unseen checks]
 I --> J
```

1. Require a teacher to name a checked preview. Learn from at least
   two different source files by content. Use the order that
   succeeded, including any postponement. Keep simultaneous checks
   distinct from ordered checks. Exclude previews produced by the
   learned instruction itself from training.
2. Reuse graph operations for learning from typed fields. Keep
   word order, repeated arguments and fixed terms. Every varying
   word must have a use and every varying argument needs a source.
   The same fixed phrase can identify a fixed sequence. Reject
   conflicting meanings and unsupported changes in layout.
3. Let the graph select a single supported meaning, recover the
   step instructions and request measurements on fresh code.
   Recheck the evidence at confirmation. A previous pass cannot
   substitute for a run on the current source.
4. Compare the short instruction and the explicit steps on the
   price exercise with fresh values and layouts, then try a second
   language. Include a missing requirement, a counterexample to a
   saved preview and missing rules. Count training cost and
   additional checks. Keep results on previously seen tasks
   separate from independent coding ability.

## Results

The [graph](../scripts/practice_routines.py) at `bec4237c` records
a phrase on a request from `--sequence-edits`. It learns the
relationship between its words and each action using the same
operations that [learn the component edits](ocelot-confirm-an-instruction.md).
The graph checks the earlier examples and their reviews before
acting and again after the last measurement. If a reviewer reports
a regressed check on a teaching example, adding another example
cannot restore support. Start a separate routine with corrected
evidence.

[The trials](../evaluation/reports/ocelot_native_20261229/learned-sequences.json)
compare the same graph with three inputs. We gave it the phrase
before it learned what it meant, spelled out each step after
teaching, then tried the phrase after teaching. Each query started
from a saved session. We supplied all tests. No locations were
provided. This measures reuse on a familiar problem.

### Prices

After four [single-edit demonstrations](../evaluation/repository_coding/joint_changes.py)
we labeled two checked changes. Each needed eight suite runs.
For each new file we changed both names and both amounts as well
as the positions of the functions. We reviewed every proposal with
a separate test suite. The untaught phrase produced no changes
and triggered no tests in all 18 cases.

| Requirement | Explicit steps passed review | One learned instruction passed review | Runs per mode | Caller questions per mode |
| --- | ---: | ---: | ---: | ---: |
| Keep the partner price | 6/6 | 6/6 | 48 | 0 |
| Leave out a reseller guarantee | 0/6 | 0/6 | 66 | 6 |
| Include both guarantees | No proposals | No proposals | 60 | 0 |

The learned and explicit instructions produced identical files
in every trial. They also had the same blind spot. Each reseller
question accompanied a proposal that **broke the missing guarantee**.
Supplying the guarantee required changing two calls and a price,
beyond the [two-placement experiment](ocelot-joint-edits.md).

### Studio

We taught five individual transformations and showed two smaller
event handlers for drawing and panning. Each five-step
demonstration needed 25 test runs. We called both changes
`respect the active pointer`. These words name a fixed sequence.
There are no variable arguments in this instance. The positions
come from fresh measurements on the real Studio parent at
`d95aa38a`.

The untaught phrase did nothing. After teaching, the phrase
and the five explicit steps each required 79 runs. Their
observations agreed and both produced the
[previously tested file](ocelot-checked-sequences.md#results)
byte for byte. The first browser attempt lacked `tsc` on the
executable path. With the existing TypeScript and Playwright
installation on the path, we repeated the comparison unchanged.
The ordinary browser, WebGL and second-press checks passed.
141 unit tests passed and five skipped. The parent failed, and
removing any of seven individual effects broke at least one check.

The instructor saves specifying steps on later requests. The cost
of searching for placements stayed the same and teaching cost
extra. These observations measure neither developer time nor
success on a new ticket.

## Try a single instruction

Use the [practice environment](ocelot-coding-ability.md#learn-from-a-working-edit)
with trusted local Python tests on Linux. This creates a disposable
directory and teaches both example sequences before the CLI reloads.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
mkdir "$work/repo"
python - "$work" <<'PY'
from pathlib import Path
import sys
from evaluation.repository_coding.learned_sequences import train
from evaluation.repository_coding.price_sequences import suite

work = Path(sys.argv[1])
for example in train(work):
    print(example["observation"]["phrase"], example["label"])
(work / "repo/fees.py").write_text(
    "def quick(): return 7\n"
    "def basefee(): return 7\n"
    "def partner(): return quick()\n"
)
suite(work / "test_fees.py", ("quick() == 12", "basefee() == 7", "partner() == 7"))
PY
python -m scripts.ocelot_code --root "$work/repo" --file fees.py \
  --load-session "$work/learned" --test-edits "$work/test_fees.py" \
  --ask-sequence "raise quick from 7 to 12 keeping basefee" --explain
```

The graph supplies `swap 7 for 12` and `call basefee for quick`.
Expect a two-line change in the preview with one repaired check
and two preserved checks. No source file is modified.

To name your own reviewed [sequence](ocelot-checked-sequences.md#try-two-instructions),
save its session and use `--teach-sequence REQUEST_ID "your phrase"`
with `--load-session` and a fresh `--save-session` path. Load that
session to demonstrate a second sequence. Save it and label the
new request with `--routine ID` using the first result's
`routine_id`. A single example gives `need_examples`. Look for
`supported` after teaching. To choose between matching routines
use `--routine ID` with `--ask-sequence`. The API equivalents are
`WorldAdapter.teach_edit_sequence` and `preview_taught_edits`.

The [tests](../tests/test_practice_routines_migrated.py) cover
repeated words, competing interpretations, invalidated evidence,
the successful order after postponement and the CLI. To repeat
the comparison with a trusted Studio checkout and its
[browser dependencies](ocelot-studio-without-positions.md), run

```bash
python -m evaluation.repository_coding.learned_sequences ../ozmastudio "$work/review.json" --browser
```
