# What if the instructor knows what is wrong but not the replacement?

30 December 2026. Freeze the first comparison at `7d38da43`. In
[the two-function repair](ocelot-joint-functions.md) the instructor
specified each signature and provided input and output examples.
Keep the damaged Ozagia module and the trusted checks. Withhold
the names of the helpers and the right field.

## What the existing learner can do

Teach the [instruction learner](ocelot-learning-instructions.md)
two examples using the Python `subscript/*` unit. Change
`bag["original"]` to `bag["wanted"]` in an assignment and
`row["old"]` to `row["new"]` in a return statement. Describe
each as `read bag original as wanted` or `read row old as new`.
Two demonstrations confined to the same return statement made
the scope too narrow. Keep that as a control.

After a restart `read task phase as id` works. The learner protects
two other occurrences inside assertions. It tries the two eligible
sites separately and together. The 36 project tests leave 3, 6 and
0 failures respectively. The pair restores the reference file.
With `project` or `depends_on` in the last position, each attempt
still fails six tests. An ordinary `?` is a literal word. It also
leaves six failures.

## Design and checks

[The Plastic Surgery Hypothesis](https://www.earlbarr.com/publications/psh.pdf)
investigates how often source changes reuse existing material.
[Getafix](https://arxiv.org/abs/1902.06111) studies how context
helps apply patterns learned from earlier repairs. Here the
lesson must explain which word is missing and where the graph
can look for values. The tests distinguish replacements.

```mermaid
flowchart TD
 A[Two described changes] --> B[Learn the role of each word]
 B --> C[Request one missing output word]
 D[Observe source units in the new file] --> E[Find other values in the same input role]
 C --> E
 E --> F[Try the completed instructions against the same tests]
 F --> G[Repeat in reverse order]
 G --> H{One stable success with live evidence}
 H -->|Yes| I[Show the full instruction and one preview]
 H -->|No| J[Withhold the patch]
```

1. Keep `--ask-edit` literal. Opt into completing a single missing
   word. Require one live taught instruction, a corresponding
   input position and a bounded list of words from matching source
   units. Do not supply alternative field names or target lines.
2. Use the existing placement and observation rules on the original
   file for each instruction. Neither a changed observation nor a
   partial repair can support a preview. Check unrelated objects,
   more than one passing word, two passing locations, changed
   evidence and withdrawing a lesson during selection.
3. Compare explicit and missing words on the same Ozagia input.
   Repeat with the weak checks and after the repair. Independently
   apply the patch, check every byte and keep the repeated-ID tests
   out of selection. Include an unrelated kind of edit and a
   counterexample where the correct word is absent from the source.

## Try a missing word

Here the caller knows the score should use the highest value.
Ocelot sees the expected score only through a test. Teach it how
to redirect a call on two small snippets, then ask which operation
could replace `min`. The examples teach form, so only `scores.py`
has to run. Use [the native CLI environment](ocelot-integration-review.md#check-the-runtime-in-isolation)
on Linux with a local test you trust.

```bash
set -eu
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/app"
git init -q "$repo"
printf 'first = read(item)\n' > "$repo/one.py"
printf 'def main(x):\n    return store(x)\n' > "$repo/two.py"
cat > "$repo/scores.py" <<'PY'
def score(xs):
    return min(xs)


def profile(xs):
    return max(xs), sum(xs)
PY
git -C "$repo" add --all
git -C "$repo" -c user.name=Guide -c user.email=demo@example.org \
  -c commit.gpgSign=false -c core.hooksPath=/dev/null commit -qm original
printf 'first = filter(item)\n' > "$repo/one.py"
python -m scripts.ocelot_code --root "$repo" --file one.py \
  --learn-edits --unit auto --describe-edit 'route read to filter' \
  --save-session "$work/first" --json > "$work/record" || test "$?" -eq 2
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/record")
printf 'def main(x):\n    return report(x)\n' > "$repo/two.py"
python -m scripts.ocelot_code --root "$repo" --file two.py \
  --learn-edits --lesson "$lesson" --describe-edit 'route store to report' \
  --load-session "$work/first" --save-session "$work/taught"
cat > "$work/test_scores.py" <<'PY'
import unittest
from scores import profile, score


class Scores(unittest.TestCase):
    def test_winner(self):
        self.assertEqual(score([8, 3]), 8)

    def test_other(self):
        self.assertEqual(profile([6, 7]), (7, 13))
PY
python -m scripts.ocelot_code --root "$repo" --file scores.py \
  --ask-edit 'route min to ?' --infer-word --test-edits "$work/test_scores.py" \
  --load-session "$work/taught" --explain
git -C "$repo" diff --exit-code -- scores.py
```

Ocelot finds `max` and `sum` in the other function. It asks the
runner to compare them against the original, then repeats the
instructions in reverse order. That costs eight suite runs. It
prints `route min to max` and a one-line patch. Changing the
expected score to 6 leaves no passing answer. Supply the full
phrase without `--infer-word` to keep complete control over the
spelling. In an ordinary instruction `?` retains its literal meaning.

[Try leaving the input blank as well](ocelot-locating-words.md#try-two-missing-words).
The graph then asks for per-test line observations of the original.

## Ozagia comparison

The [evaluator](../evaluation/repository_coding/record_functions.py)
constructs the same fault in the two helpers as before. It
allows only field changes in those two expressions to reach the
test runner. Touching any assertion would fail the exercise.
It runs the 36 original tests on each permitted proposal.
The teaching examples now use `--unit auto`.

| Supplied after restart | What happened | Suite runs for selection |
| --- | --- | ---: |
| `read phase as ?` after omitting object names in training too | 102 possible words in strings. Withheld. | 0 |
| `read task phase as id` | Both places changed. | 4 |
| `read task phase as ?` | Same two changes. Only `id` worked. | 32 |
| The [function group](ocelot-joint-functions.md) with signatures and labelled examples | Same patch. One passing combination. | 10 |

The named examples led to `subscript/string`. That restriction
mattered. The new [rules](../scripts/practice_completion.py)
used the learned input role to find four other words on `task`.
With the wrong key still in both helpers there were 13 distinct
versions to test, including the original. Using `description`,
`project` or `depends_on` left failures. The chosen patch
reproduced the file exactly. Both additional repeated-ID checks
passed. No patch appeared on the correct file or under the weak
suite, which also passed on the broken file.
[The report](../evaluation/reports/ocelot_native_20261229/record-functions.json)
records the comparisons under `instruction`. The current replay
also needs [one example of a check to keep](ocelot-locating-words.md#a-keep-example-that-matters).
[The same replay](ocelot-record-expressions.md#two-expressions-restored)
checks them against the earlier teaching methods.

A missing word must fill one output position that replaced a
known input position. The graph considers up to four distinct
words made of ASCII letters, digits and underscores, up to 128
characters each. The [placement rules](../scripts/practice_placements.py)
try up to ten eligible sites individually and compare pairs when
no single placement works. If another site already has the
proposed result, a single change can be measured only when
every such site supplied that word and matches the whole proposed
unit. A conflicting context, a tie or unstable evidence can
withhold every change. The [tests](../tests/test_practice_completion_migrated.py)
also cover unrelated objects, withdrawn examples, invalidated
checks and new evidence after restart.

The project, file, object, incorrect word, taught command and
tests are supplied. This is a supervised repair of an inspected
module. Passing the tests only distinguishes the observed choices.
