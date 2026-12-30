# Learning two return expressions together

30 December 2026. Start at `aa2371b5`. In the [Ozagia
comparison](ocelot-checking-functions.md#what-the-project-tests-established),
the evaluator supplied a correct companion function on each
trial. Now change both uses of `id` to `phase` in the same copy of
the module. Keep the ambiguous examples and the original 36 tests.

## Baseline

| Version | Failed project tests |
| --- | ---: |
| Both helpers wrong | 6 |
| Repair only the list | 3 |
| Repair only the lookup | 6 |
| Reference file | 0 |

I ran the single-function command on each helper with the other
one still wrong. Both proposals were withheld. The correct lookup
does not change a single result when the list is wrong. Choosing
only candidates that reduce the number of failures would discard
it. [Parsel](https://proceedings.neurips.cc/paper_files/paper/2023/file/6445dd88ebb9a6a3afa0b126ad87fe41-Paper-Conference.pdf)
studies searching implementations of dependent functions as a
group. Here the instructor names the group and supplies the
observations. We can compare all choices under a small budget.

## Plan

```mermaid
flowchart LR
 A[Observe functions in one snapshot] --> B[Learn the compatible expressions for each]
 B --> C{At most eight combinations}
 C -->|No| D[Withhold the whole change]
 C -->|Yes| E[Run all combinations in both orders]
 E --> F{One stable passing version}
 F -->|No| D
 F -->|Yes| G[Read back each winning expression]
 G --> H{All verified against their labels}
 H -->|No| D
 H -->|Yes| I[Preview one patch and keep all drafts]
 I --> J[Confirm individual lessons on fresh inputs]
```

1. Support two to four supplied collection functions and one trusted
   suite. Build the product of the possibilities in the graph.
   Preserve the original controls for single functions.
2. Withhold on a tie, lost observations, changed tests, changed source,
   an unresolved input or an invalid member. Test a changed reader,
   a changed comparison, three functions, reversed order and fresh
   confirmation after restart.
3. Repeat the baseline with the two functions together. Compare all
   four alternatives against the weak and full suites. Apply the
   proposed patch independently. Check the whole file and two extra
   repeated-ID tests kept out of the decision.

## Try two functions

Both functions below return the wrong field. The labels agree with
both choices. The second test checks both answers at once. Use
[the isolated runtime](ocelot-integration-review.md#check-the-runtime-in-isolation)
on Linux. Only supply tests you trust to run locally.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
demo="$(mktemp -d)"
mkdir "$demo/src"
cat > "$demo/src/indexes.py" <<'PY'
def titles(books):
    return [b["author"] for b in books]


def credits(books):
    return [b["title"] for b in books]
PY
cat > "$demo/group.json" <<'JSON'
{
  "functions": [
    {
      "name": "titles", "parameters": ["books"], "collection": {"record": "b"},
      "examples": [
        {"inputs": {"books": [{"author": "A", "title": "A"}]}, "output": ["A"]},
        {"inputs": {"books": [{"author": "B", "title": "B"}]}, "output": ["B"]}
      ]
    },
    {
      "name": "credits", "parameters": ["books"], "collection": {"record": "b"},
      "examples": [
        {"inputs": {"books": [{"author": "A", "title": "A"}]}, "output": ["A"]},
        {"inputs": {"books": [{"author": "B", "title": "B"}]}, "output": ["B"]}
      ]
    }
  ]
}
JSON
cat > "$demo/test_indexes.py" <<'PY'
import unittest
from indexes import credits, titles


class IndexTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual((credits([]), titles([])), ([], []))

    def test_together(self):
        books = [{"title": "River", "author": "Kim"}]
        self.assertEqual((credits(books), titles(books)), (["Kim"], ["River"]))
PY
python -m scripts.ocelot_code --root "$demo/src" --file indexes.py --explain \
    --learn-function "$demo/group.json" --test-edits "$demo/test_indexes.py" \
    --save-session "$demo/lessons"
```

The graph requests ten runs. It tests the original file, the four
pairs of expressions, then the same versions in reverse order.
Only one pair passes. The preview replaces both expressions in
one patch and leaves `indexes.py` untouched. The two lesson IDs
follow the order of the request. [Confirm a lesson with new
labels](ocelot-recall-function.md#try-a-second-caller) before
reusing it. An ambiguous result can include questions for
individual functions. Supply more labelled examples in the
corresponding entries of `group.json` before another attempt.

## Result on the two Ozagia helpers

In [the replay](../evaluation/reports/ocelot_native_20261229/record-functions.json)
the two weak tests still leave a tie. Of the same four
combinations under the full 36 tests, only the pair using `id`
twice fixes all six failures. Neither isolated attempt produced
a patch. The [evaluator](../evaluation/repository_coding/record_functions.py)
applied the joint patch to another copy, recovered the reference
file byte for byte and ran the two extra repeated-ID checks.
Both passed. After a restart both drafts were confirmed on
fresh observations and recalled independently. The [same command
as for one expression](ocelot-record-expressions.md#two-expressions-restored)
includes the joint comparison.

The instructor specified two names, their parameters, a loop
variable, input and output examples, a file and a suite. This is
a deliberate fault in a known module. It measures choosing
compatible expressions once the functions are identified.
It says nothing about finding those functions from a ticket.

The [group rules](../scripts/practice_function_groups.py) form
the combinations, choose a result and decide whether to keep
the drafts. Existing [graph terms](../scripts/practice_function_checks.py)
check the evidence. The adapter translates the supplied examples,
renders the exact source spans, runs the requested checks and
parses the result. [Tests](../tests/test_practice_function_groups_migrated.py)
remove each group rule, change the observations during readback
and interrupt the comparison. They also verify that a file already
meeting the labels and suite keeps its spelling. Limits are two
to four fresh collection functions with one return site each,
one file and at most eight combinations. A change to any
observation being checked can block the entire patch.

The [next comparison](ocelot-completing-instructions.md#ozagia-comparison)
withholds both signatures and the correct key. Two examples of
redirecting an unrelated read teach the operation instead.
