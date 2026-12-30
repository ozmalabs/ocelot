# Can the project answer a question?

30 December 2026. At `d2eab167` the [record learner](ocelot-record-shapes.md)
can ask which field identifies a row. An existing test suite may already
distinguish the alternatives. The CLI accepts `--test-edits` for working
edits, but a function learnt from examples has no such option.

## Evidence and limits

[Smith and colleagues](https://people.cs.umass.edu/~brun/pubs.php?bib=pubs%2Fbrun.bib&key=Smith15fse)
assessed repairs with tests kept out of the repair process and found
that passing the original suite could hide poor generalisation.
[Structured Comp-UT](https://arxiv.org/abs/2612.20535) studies
checking fixes and regressions separately in offline evaluation.
[Test-Centric Code Generation](https://arxiv.org/abs/2612.05192)
investigates using different kinds of tests to distinguish candidate
implementations. Ocelot needs its own measurements. Use the existing [comparison rules](../scripts/practice_checks.py)
and trusted test runner. Keep separate inputs for evaluating transfer.

## Plan

```mermaid
flowchart LR
 A[Examples] --> B[Find all compatible expressions]
 B --> C{One to eight choices}
 C -->|No| D[Withhold the patch]
 C -->|Yes| E[Run baseline and candidates in both orders]
 E --> F{Same files and stable named checks}
 F -->|No| D
 F -->|Yes| G[Compare fixes and regressions]
 G --> H{One candidate passes everything}
 H -->|None| D
 H -->|Several| I[Keep the question open]
 H -->|Yes| J[Read back and verify against examples]
 J --> K[Preview a draft]
 K --> L[Check fresh labels before reuse]
```

1. Start with a new collection function in a supplied file. Have
   the graph specify the comparisons. Never take the first few
   members of a larger set. Keep the ordinary learning path when
   the user does not opt in to running trusted tests.
2. Check the original and all alternatives twice. Require matching
   source digests, suite identity and complete sets of test names.
   Preserve passing tests and account for every failure. A test
   result must never be substituted for a labelled example.
3. Change the examples in the two Ozagia exercises so two keys
   agree. Leave the rest of the module intact. Compare no checks,
   a weak subset and the full 36-test module. Withhold changes if
   tests conflict, the evidence changes or no unique result remains.
   Measure held-out inputs including repeated IDs. Report the
   original and extra supervision separately.

## Try the comparison

Use the [runtime for the existing CLI](ocelot-integration-review.md#check-the-runtime-in-isolation).
This option executes trusted local Python code on temporary copies
using the Linux unittest runner. The two books in the examples have
the same title and ISBN within each record. Only the test on
`Wind` distinguishes the keys.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
demo="$(mktemp -d)"
mkdir "$demo/src"
printf 'def index(books):\n    return {}\n' > "$demo/src/shop.py"
cat > "$demo/examples.json" <<'EOF'
{
  "name": "index",
  "parameters": ["books"],
  "collection": {"record": "book"},
  "examples": [
    {"inputs": {"books": [{"title": "lake", "isbn": "lake"}]},
     "output": {"lake": {"title": "lake", "isbn": "lake"}}},
    {"inputs": {"books": [{"title": "bay", "isbn": "bay"}]},
     "output": {"bay": {"title": "bay", "isbn": "bay"}}}
  ]
}
EOF
cat > "$demo/test_index.py" <<'EOF'
import unittest
from shop import index


class IndexTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(index([]), {})

    def test_different(self):
        book = {"title": "Wind", "isbn": "x"}
        self.assertEqual(index([book]), {"x": book})
EOF
python -m scripts.ocelot_code --root "$demo/src" --file shop.py --explain \
    --learn-function "$demo/examples.json" --test-edits "$demo/test_index.py"
```

The graph asks for the original and both possible expressions,
followed by the same versions in reverse order. The title key
leaves one test failing. The ISBN key fixes it and keeps the
empty case passing. The CLI previews the change.

```diff
 def index(books):
-    return {}
+    return {book["isbn"]: book for book in books}
```

Try removing `--test-edits "$demo/test_index.py"`. The CLI asks
about a new record with different values. Keeping the test
option and removing the second test method lets both candidates
pass. The graph asks again. When a subset of the alternatives
survives, only that subset gets a vote on the question.

This option applies to a fresh `--learn-function` lesson with
`collection` and one `--file`. A marked call is also supported.
Each run accepts up to 128 named checks. A set larger than eight
programs gives `too_many` and zero runs. A failing or unstable
comparison withholds the patch. Without a fresh example the
successful result remains a draft. To save it, add
`--save-session "$demo/draft"`. Confirm on
[new observations](ocelot-record-expressions.md#try-an-ambiguous-lookup)
before attempting `--recall-function`. Those observations must
distinguish the program without using test results as labels.

## What the project tests established

The [replay](../evaluation/repository_coding/record_functions.py)
uses Ozagia `1b954697`. In each of two trials the evaluator
changed one correct use of `id` to `phase` and supplied the rest
of the original module. The two labels per helper agree with
**both** versions. The Python adapter ran trusted pytest tests
with separate checkouts for every measurement. The ordinary CLI
example above uses its existing unittest runner.

| Evidence per helper | Sequence helper | Lookup helper |
| --- | --- | --- |
| Two example results | Ask | Ask |
| Also test malformed inputs and cycles | Ask | Ask |
| Two examples and all 36 tests | Exact repair, 6 failures fixed | Exact repair, 3 failures fixed |

The original and both candidates ran twice on each suite. That is
12 calls to the checker per helper, including repeats of the
starting implementation. Neither selected change lost a passing
test. Applying the patches independently reproduced the complete
reference file each time. [Outcomes](../evaluation/reports/ocelot_native_20261229/record-functions.json)
are under `disambiguation`. The [two repeated-ID
checks](ocelot-record-expressions.md#two-expressions-restored)
were kept out of selection. Run the same
[replay command](ocelot-record-expressions.md#two-expressions-restored)
to include this experiment.

The [comparison rule](../scripts/practice_function_checks.py)
checks matching source and suite digests, outcomes on repeated
runs, and the complete inventory of test names. The working-edit
and function paths [share the same outcome comparison](../scripts/practice_seed_lib.py).
[Tests](../tests/test_practice_function_checks_migrated.py) also
change the stored evidence, interrupt a checker, remove the graph
rule and vary which of three programs pass. A successful check
only distinguishes the alternatives the graph can currently
express. The instructor still selects the file, function,
example pairs and suite.

When the other function is wrong as well,
[compare the return expressions together](ocelot-joint-functions.md#try-two-functions).
Both isolated repairs failed the same project checks.
