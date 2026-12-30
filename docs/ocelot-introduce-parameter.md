# Move a literal into a parameter

31 December 2026. The [single failing call](ocelot-following-a-failure.md)
experiment exposed a distinction. The SDK at `02be9ca1` forwards
an option and also replaces a constant inside its receiver. Two
other functions in that revision replace a count bound with a
parameter. The replacement in `_validated_requests` is the only
change to that module. In `_validate_trial` a second 128 remains
part of an unrelated shift expression.

## Question and controls

[Introduce Parameter](https://www.jetbrains.com/help/pycharm/introduce-parameter.html)
lets an instructor choose the expression and which occurrences
should change. [Refazer](https://arxiv.org/abs/1608.09000)
studies transformations learned from examples of edits. Here
the examples should establish both how the old literal survives
and which use the parameter replaces. The reading of a failing
call should still identify the new name and the declaration.

At `781c271e` I showed two unrelated statements of the form
`return 1 <= len(items) <= 128` in short Python functions. The
demonstrations introduced a keyword-only default of 128 and used
the new parameter once at the end of the comparison. With an
extra argument in one function the lesson failed with
`inconsistent_layout`. With equal widths the graph learned the
short template but could not use it in either SDK function.
Each attempt stopped after two readings in both conditions.

## Plan

```mermaid
flowchart TD
 A[Show two small functions with different new names] --> B[Align the parameter and replaced token]
 B --> C[Require full replay of both demonstrations]
 C --> D[Locate one matching syntax context in a different function]
 D --> E[Preserve the literal in the signature and replace the selected use]
 E --> F[Run a failing caller and check a different value after restart]
 E --> G[Compare both SDK functions and the complete modules]
 G --> H[Check real callers with other dependencies supplied]
 E --> I[Change form, position, scope and number of matching values]
```

1. Keep the graph responsible for learning and selecting the edit.
   If the old value varies between examples it must be copied
   from the new input. Otherwise require the observed constant.
   Vary the new name, function name and pre-existing arguments.
   Give no line, column or syntax selection at inference.
2. Require one unambiguous literal in the observed role, and a
   fresh parameter. Preserve whitespace, the calling convention
   shown and the rest of the target. Keep calls, expressions and
   nested changes outside this first test. Repeat in reverse order.
3. Separately teach an ordinary optional argument in a different
   use. Try the inspected `with_prev` change in Funcy `441d6ce`.
   Measure the actual dictionary of tests passed and failed and
   full module equality. A different template can miss a case.
4. Test the two direct replacements in the SDK. Keep the third,
   `_dependencies`, as a control because it also needs a validation
   call. Give the other files from the revision where necessary.
   Check each new function with its actual callers. A replay of an
   inspected function measures instruction following only.

## Results

At `965e8861` the [graph](../scripts/practice_parameters.py)
learned the added parameter and the use of the old constant. It
checks the surrounding expression and both adjacent token kinds.
If the value varies between lessons, it can copy a new value from
the same position in the target expression. Otherwise it keeps the
fixed value. The rule replays both entire demonstrations, including
the positions of the syntax groups. A second plausible match in
the same function blocks the edit.

The [21 checks](../tests/test_practice_parameters_migrated.py) passed.
Examples showing 128 twice did not select a target with 47. Varying
the teaching to 128 and 200 allowed 47, preserving it as the new
default. A changed operator, duplicate occurrence, local name or
nested scope also blocked the proposed change.

### Funcy

Two short examples introduced a positional-or-keyword parameter
with default `None` and used it instead of the value in a list.
With one old and one failing caller, the graph inferred `vary fill`
in six runs. The [proposal](../evaluation/reports/ocelot_native_20261229/introduce-parameter/funcy.json)
matched the entire `funcy/seqs.py` from `441d6ce`. The changelog
was outside the exercise. The original passed one of four checks.
The proposal passed all four, including a positional sentinel on
an iterator and an empty input. This Python 2 module no longer
imports on this interpreter. The test executed only the unchanged
function definition from each version with `tee`, `chain` and
`izip = zip`. Reversing the demonstrations or keeping both examples
the same width gave identical submissions.

### SDK

The [first exercise](../evaluation/reports/ocelot_native_20261229/introduce-parameter/sdk-initial.json)
identified a [problem with subtests](ocelot-observing-subtests.md).
In the [repeat](../evaluation/reports/ocelot_native_20261229/introduce-parameter/sdk-replay.json) each request
began with the Python package and the seven owner scale tests from
SDK `02be9ca1`. I restored just the named function from `87cdc8df`.
The graph received the file and full test suite, with no function
name, option name, position or instruction. Two examples taught
the count limit of 128. Every visible test was also used for
selection. There were no held tests in the SDK exercise.

| Restored function | Start | After | Suite runs | Bytes recovered |
|---|---:|---:|---:|---|
| `_validated_requests` | 1/7 | 7/7 | 6 | Entire requirements module from parent |
| `_validate_trial` | 1/7 | 7/7 | 6 | Entire schedule module with caller changes supplied |
| `_dependencies` | 0/7 | 0/7 | 2 | No attempt beyond the two observations |

Both successful edits passed twice. The shift expression in
`_validate_trial` kept its original 128. Swapping the lessons and
removing the extra parameter both left the entire report unchanged.
The third task needs a call to a validator around the new parameter.
The graph made no claim about the remaining files in this commit.

## Try it in the other direction

At `92187e4e` the [command-line example](../evaluation/repository_coding/parameter_demo.sh)
reads the two real changes directly from Git, calling them `allow
owner_limit` and `allow demand_limit`. After a restart a test of
a new invoicing function supplied the word `ceiling`. Ocelot
preserved the old default, changed one comparison and left an
unrelated function alone. Both tests passed. The CLI explains
which value is still the default.

```bash
bash evaluation/repository_coding/parameter_demo.sh ../ozma-sdk
```

To rerun the [history measurements](../evaluation/repository_coding/transfer/parameter_defaults.py),
use local repositories containing the listed revisions.

```bash
work=$(mktemp -d)
study=evaluation.repository_coding.transfer.parameter_defaults
python -m "$study" ../ozma-sdk "$work/sdk.json"
python -m "$study" "$libraries/funcy.git" "$work/funcy.json" --funcy
```

Use `--reverse` or `--equal` and new output names for the controls.
These are guided examples designed after inspecting the changes.
