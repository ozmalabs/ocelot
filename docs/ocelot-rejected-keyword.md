# What can Ocelot learn from a call that never entered its target?

31 December 2026. In the [frozen comparison](ocelot-native-library-transfer.md#results-at-34c94d11)
three calls supplied new keyword arguments. Their Python functions
never began. Reading body coverage again cannot identify them.
The test knows a name missing from the source. Can the graph use
that word in a lesson, including in the body of the function?

## Research and decision

[Python's call semantics](https://docs.python.org/3.14/reference/expressions.html#calls)
require a formal parameter or a keyword collector to receive the
name. The [monitoring API](https://docs.python.org/3.14/library/sys.monitoring.html#callback-function-arguments)
can report the actual callable. In a small CPython 3.14.10 run,
the CALL event and the innermost traceback shared the frame and
offset 18. The exception event used offset 24. The compiled
[CALL_KW](https://docs.python.org/3.14/library/dis.html#opcode-CALL_KW)
had an explicit tuple of names, even though the call was rejected.
Use the call and traceback, without parsing exception messages.

[PyTER](https://prl.korea.ac.kr/papers/fse22.pdf) uses runtime
and static evidence together to narrow repairs. Here a much narrower
check is feasible. Compare the actual call with the callable's
signature, then with a declaration in the pinned file. Keep the
decision about a missing word in the graph. The [fault localization
study](https://arxiv.org/abs/2610.25826) cautions against using better
location alone as a repair score. Following the [validation
evidence study](https://arxiv.org/abs/2607.28871), require a failing
original and repeat the comparison. A newly accepted call can
still compute the wrong result.

## Plan

```mermaid
flowchart TD
 A[Record the failing call in the guest] --> B[Compare independent readings]
 B --> C[Derive the one extra keyword in the graph]
 C --> D[Check all failures agree on function and name]
 D --> E[Report the declaration or explain the refusal]
 E --> F[Read a missing output word in a demonstrated edit]
 F --> G[Try eligible operations on that function]
 G --> H[Check successful behavior twice]
 H --> I[Test old callers and an unseen value separately]
 D --> J[Measure location on the ten now exposed changes]
```

1. Opt in with `--compare-lessons --rejected-keyword` on one
   Python file and a trusted suite. Keep ordinary traces, frame
   restrictions and comparisons unchanged. Report only names,
   arities and code identity from the guest. Do not transmit live
   objects, test source, argument values or diagnostic text.
2. Start with module functions and direct calls using literal
   keyword names. Reject unsupported call shapes, missing required
   arguments, duplicate bindings, multiple extra names, ordinary
   exceptions inside a function, disagreement and changes of source
   or test inventory. Reproduce the observation through an alias.
3. Given two examples per operation and a restarted session, compare
   different uses of the missing word. The graph must withhold a
   preview on a tie, stale evidence or insufficient budget. Test
   another function of the same shape in the file.
4. Score a correct diagnosis separately from a repair. Reuse the
   exposed library cases with the old teaching unchanged. Check
   at least one concrete sibling change, where suitable. Any new
   teaching from inspected changes is a supervised exercise. Never
   revise a frozen answer.

## Try it

With the [usual setup](ocelot-coding-ability.md#learn-from-a-working-edit),
CPython 3.14 and Bubblewrap, run

```bash
bash evaluation/repository_coding/keyword_demo.sh
```

The [demo](../evaluation/repository_coding/keyword_demo.sh) starts with no
lessons. It supplies the file and two tests. The first checks an
existing call. The second calls an alias of `draw` with an unknown
keyword. The graph reports `draw.py`, line 1, `draw` and `factor`
without proposing a change.

It then learns addition and multiplication from two examples each.
The examples use `weight` and `scale`. On reloading that session, the
test that expects 12 for 4 and 3 distinguishes the operations. Ten
runs produce a preview of `draw(width, factor=1)` returning
`build(width * factor)`. The script checks the patch on a copy.
Both supplied tests and three extra checks pass. These cover zero,
a negative value and the unchanged interface of another function.

For a local Python file and trusted tests, this command diagnoses
without a saved session. It returns code 2 when it withholds a patch.

```bash
python -m scripts.ocelot_code --root "$repo" --file draw.py \
    --compare-lessons --rejected-keyword --test-edits "$tests" --explain --json
```

Add `--load-session "$state" --trial-budget 10` to compare two
eligible lessons. Teach each with `--learn-edits --within --unit
'function_definition/*'` and `--describe-edit`. An eligible
lesson must put the missing word into a parameter with a default and
refer to it in the body. An attribute suffix or keyword label does
not count as a read. This is a structural check. An unused expression
or a weak test can still allow an incorrect change.

## What the measurements mean

At `6f9efab2` the [graph rules](../scripts/practice_keywords.py)
agree on the one extra name in each of three historical failures.
Each of the ten cases ran the original three public methods twice
through a [trusted unittest adapter](../evaluation/repository_coding/transfer/rejected_calls.py).
Both independent replays gave the same [report](../evaluation/reports/ocelot_native_20261229/library-transfer/rejected-calls.json).

| Revision | Function on the parent | Rejected name |
| --- | --- | --- |
| `93e50a42` | `difference`, line 1902 | `initial` |
| `78405e9b` | `groupby_transform`, line 1764 | `reducefunc` |
| `afd2e3b4` | `circular_shifts`, line 2990 | `steps` |

The remaining seven produced no diagnosis. None of the eleven
frozen lessons taught how to use a new parameter. **Zero repairs.**
Run the comparison using the same history and `six.py` as the
[frozen study](ocelot-native-library-transfer.md#reproduce-the-comparison).

```bash
python -m evaluation.repository_coding.transfer.rejected_calls "$REPO" "$SIX" \
    evaluation/reports/ocelot_native_20261229/library-transfer/selection.json \
    "$out/rejected-calls.json"
```

The [guest observer](../scripts/ocelot_keyword_calls.py) uses CPython
`CALL_KW` and a bounded tail of 64 calls. It can miss a call after
unwinding through many others. It cannot read `**options` this way.
The graph checks the declaration, required arguments and names
against each failing observation. This mode covers one module,
direct functions and ordinary parameters. It excludes methods,
decorators, positional-only parameters, variable argument lists
and disagreements. A rejected call could also indicate a mistake
in its caller. Check the intended API before accepting a preview.
