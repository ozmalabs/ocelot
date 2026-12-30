# Can a test distinguish which lesson to use?

31 December 2026. Start with the [reached statement](ocelot-reached-statements.md)
exercise. It still needed `guard`. The question here is whether supplying
a file and a failing suite suffices once several changes have been
demonstrated, even if the instructor supplies no operation or operands.
This implements the [proposed comparison of guidance levels](ocelot-coding-research.md#4-measure-transfer-beyond-a-familiar-diff).
It also tests what happens when the upstream suite admits a wrong change.

## Plan before trying the comparison

```mermaid
flowchart LR
 A[Demonstrate several operations on other examples] --> B[Restart and collect eligible lessons]
 B --> C[Bound all tests before trying them]
 C --> D[Read the failing regions and complete the words]
 D --> E[Verify each tested change independently]
 E --> F{How many distinct supported results?}
 F -->|None| G[Report the gap]
 F -->|One| H[Show one checked preview]
 F -->|Several| I[Ask for another check]
 I --> J[Rerun on a more discriminating suite]
```

* Require an explicit request to compare the lessons using trusted
  checks. Let the graph build the requests from its verified
  demonstrations. Keep the same syntax and coverage requirements as
  the single-instruction exercise. Exclude missing output-only words,
  operations needing a review, and steps with no independent evidence.
  Account for exclusions. Do not turn a question into permission.
* Budget for all eligible comparisons. An untried alternative,
  changed lesson, inconsistent parent, exhausted budget or uncertain
  location must prevent a silent selection. Verify every comparison
  belongs to this request, this source and the unchanged suite.
* On the known Ozma parent, try a guard, a competing operation that
  can omit the call and at least one operation with different syntax.
  The current tests cannot distinguish retaining the call from omitting
  it. First withhold the check using an initialized event. Then add it.
  Compare the returned text with the known region only after both runs.
  Try another task where the guard would be wrong. Change the order
  of training. Track the demonstrations, suite runs and extra evidence.
* The user still picks a file and tests. New source inspection,
  arbitrary commands, generating project-specific strategies and
  applying patches are outside the comparison.

## What the checks decided

On the [same Ozma parent](ocelot-reached-statements.md#result) six
of 22 checks failed. The instructor chose four kinds of change and
demonstrated each twice in unrelated functions. After restarting, the
graph had only the saved lessons, `agent/multiseat/seat.py` and access
to tests. It received no operation, words, line number or target diff.

| Demonstrated change | Original 22 checks | With one more check |
| --- | --- | --- |
| Clear the field instead of calling its method | All passed | One failed |
| Call the method if the field is set | All passed | All passed |
| Return early if the field is missing | Five failed | Five failed |
| Swap two arguments of `join` | No matching input | No matching input |
| **Preview** | **Withheld** | **Guard the call** |

The added check required `stop` to signal an initialized event. The
answer was `guard self _stop_event set`. It reproduced one of the 22
changed regions in `seat.py` at `7e0c325f`. Reversing the teaching
order gave the same answer and observations. All 24 tests passed in
a separate run that included one more check withheld until grading.
That check waited for the event and expected a single cleanup across
two calls to `stop`. This was an inspected failure. The instructor
chose the demonstrations and the distinguishing check after seeing it.

The [CLI test](../tests/test_practice_comparison_migrated.py)
supplied a different file and suite after restarting. Ocelot chose
`lead with worker before job` in six runs, swapping the arguments of
`join(job, worker)`. The tests also change which of the three
competing edits is correct, remove evidence between trials, and check
that two names for one patch count as a single outcome.

## What the graph compares

[Two rules](../scripts/practice_comparison.py) collect and compare
the lessons. At present a lesson must have a verified pattern in the
requested language, cover an isolated region and have one to three
variable words recoverable from its inputs. `--explain` lists exclusions.
A conflict between instructions, an unresolved alternative or changed
evidence prevents selection. The graph checks the lesson and each
original and proposed result again before returning a unique patch.

Each Ozma comparison used 14 suite runs. Two readings of the original
were shared. Three lessons found a region and each tested the original
and proposed text twice. Ocelot reserved 18 runs before starting in
case the fourth lesson matched too. A budget of 17 yielded no runs.
See the [measurements and patch](../evaluation/reports/ocelot_native_20261229/compare-lessons.json).
The JSON reply keeps `lesson_comparison` separate from `comparison`,
which lists the checks fixed and preserved by the selected preview.

## Try it

Use a session with [demonstrations inside functions](ocelot-reached-statements.md#try-it).
With your own example and trusted Python unittest file, run

```bash
python -m scripts.ocelot_code --root example --file announce.py \
  --load-session taught --compare-lessons --test-edits test_job.py \
  --trial-budget 18 --explain --json
```

The command runs code and leaves the source file untouched. For the
historical replay, use the [seat test environment](ocelot-local-substitutions.md#try-it)
and a fresh output path. The [exercise](../evaluation/repository_coding/compare_lessons.py)
includes the eight demonstrations and runs trusted project code.

```bash
OZMA_NO_LLM=1 python -m evaluation.repository_coding.compare_lessons ../ozma \
  /tmp/compare-lessons.json --check
```
