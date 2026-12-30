# A separate check on sixteen libraries

31 December 2026. Freeze the graph at `dd133315` **before**
acquiring these histories. The goal is to tell how often two narrow
coding abilities transfer, without designing demonstrations from the
answers. Preserve all attempts, including unsupported cases. Do not
tune the first scores.

## Population and order

Select these repositories by topic, including libraries for decorators,
options, caches, calls and configuration. This is a convenience sample.
It does not estimate how often Ocelot can finish a typical task.

- [jd/tenacity](https://github.com/jd/tenacity)
- [litl/backoff](https://github.com/litl/backoff)
- [micheles/decorator](https://github.com/micheles/decorator)
- [GrahamDumpleton/wrapt](https://github.com/GrahamDumpleton/wrapt)
- [pytest-dev/pluggy](https://github.com/pytest-dev/pluggy)
- [pytest-dev/pytest-asyncio](https://github.com/pytest-dev/pytest-asyncio)
- [python-attrs/attrs](https://github.com/python-attrs/attrs)
- [python-attrs/cattrs](https://github.com/python-attrs/cattrs)
- [mahmoud/glom](https://github.com/mahmoud/glom)
- [Suor/funcy](https://github.com/Suor/funcy)
- [aio-libs/async-lru](https://github.com/aio-libs/async-lru)
- [dbader/schedule](https://github.com/dbader/schedule)
- [joblib/joblib](https://github.com/joblib/joblib)
- [agronholm/apscheduler](https://github.com/agronholm/apscheduler)
- [Textualize/rich](https://github.com/Textualize/rich)
- [pallets/jinja](https://github.com/pallets/jinja)

Take each default branch tip once. Record failures to acquire a
repository and do not replace it. Pin those revisions before selecting
changes. Reuse [the inventory](../evaluation/repository_coding/syntax_units.py)
over the newest 2,000 first-parent commits. Require one parent and
1–128 added and 1–128 removed lines in the file. Keep the previous
history and test-path exclusions for each study. Read sources as
text. Do not install or execute any of the selected projects. The two
exercises may use the same projects or even the same versions, so
leave both sets unopened until their answers are recorded.

```mermaid
flowchart TD
 A[Freeze the graph, methods and teaching choices] --> B[Record available revisions]
 B --> C[Select all eligible parameter additions]
 B --> D[Select one eligible name change per commit]
 C --> E[Try five direct lessons]
 C --> F[Try the same lessons plus three factory lessons]
 D --> G[Use the first two independent examples per role]
 G --> H[Name the declaration and both spellings, with and without location]
 G --> I[Reverse the examples and check already changed files]
 E --> J[Seal and grade all responses]
 F --> J
 H --> J
 I --> J
```

## Adding a parameter

Use [the same filter and examiner](../evaluation/repository_coding/transfer/keyword_history.py)
as in [the first 78](ocelot-learning-argument-placement.md).
Supply a simulated rejected call to the right function with the new
keyword and all required parameters. Allow at most 22 readings.
The examiner always fails. Repetition of the same proposal is required,
and releasing **any** patch would invalidate the run. Compare five
fixed lessons to those same five plus the three pairs from
[the factory study](ocelot-passing-an-outer-option.md). Report
how many proposals matched the function alone, how many matched
the entire module and how many cases led to an unsuccessful attempt.
Count a refused input in the denominator. This measures proposal
coverage under strong instruction, with no behavioral credit.

## Applying an instructed name change

Use [the previous role split](../evaluation/repository_coding/transfer/role_history.py)
on this new collection. For each role the first two qualifying
examples have distinct spellings, revisions and file versions.
Exclude overlap with teaching and keep every subsequent test case.
Report how many original items remain after this split. Count an
unusable lesson against **all** its test cases. Do not swap in
lessons or retry with additional assistance.

In both examples and requests identify the enclosing declaration
and give both spellings. Teach from raw Git commits with automatic
unit inference. Separately score a request without a location, the
same request with the correct unit location and ordinary global
string replacement. Repeat the location-free request on the finished
file. Reverse the order of demonstrations in a fresh session.
Distinguish exact isolated changes from exact files and count every
different result. These instructions reveal part of the answer.
They measure editing, not finding the intended change from a bug
description.

## Recording

Only the selectors and scorers need the revised texts. During the
edit, the role study separately supplies the revised file for a
no-repeat control using a new load of the lesson. Do not use it as
feedback. Publish hashes, revisions, addresses, statuses and counts.
Keep the source files and temporary teaching sessions out of the
repository. Preserve a changed scoring decision or implementation
after exposure as a separate development result.

## First results

The [pins](../evaluation/reports/ocelot_native_20261229/separate-libraries/pins.json)
include all sixteen repositories. The plans and the code for the two
comparisons were committed at `5d3143f4`. The first answers were
committed at `05473185` before either comparison was scored.

### Parameters

The [filter](../evaluation/reports/ocelot_native_20261229/separate-libraries/parameters-selection.json)
considered 9,351 file pairs. There were 72 eligible functions, including
nine where removing the newly forwarded arguments would recover the
original body in the Python syntax tree. All 72 received a comparison.

| Lessons | Readings | Attempted | Exact function | Exact module |
| --- | ---: | ---: | ---: | ---: |
| [Five direct](../evaluation/reports/ocelot_native_20261229/separate-libraries/parameters-direct-grade.json) | 160 | 4 | 0 | 0 |
| [Also three nested](../evaluation/reports/ocelot_native_20261229/separate-libraries/parameters-factories-grade.json) | 164 | 5 | 0 | 0 |

The additional attempt was on Wrapt `1ec71e0d` in `lazy_import`.
Neither experiment returned a patch. The three exact functions on
the earlier development set did not carry over to this sample.

### Named changes

The [selection](../evaluation/reports/ocelot_native_20261229/separate-libraries/roles-selection.json)
considered 9,113 file pairs and found 122 changes. The split assigned
43 to teaching, excluded two and retained 77 targets. All groups with
targets received a supported lesson.

| Method | Exact isolated edit | Of those, entire file | Different edit | Unchanged |
| --- | ---: | ---: | ---: | ---: |
| [Give the name and spellings](../evaluation/reports/ocelot_native_20261229/separate-libraries/roles-named-grade.json) | 18 | 3 | 0 | 59 |
| Also locate the unit | 19 | 3 | 0 | 58 |
| Replace the string everywhere | 37 | 19 | 40 | 0 |
| Leave the file alone | 0 | 0 | 0 | 77 |

Without a location the 18 matches came from Funcy (11), Cattrs (5)
and Joblib (2). Of the remaining 59 requests, 44 needed clarification,
eight gave no change and seven were refused. The graph left all 77
completed files alone. [Reversing the examples](../evaluation/reports/ocelot_native_20261229/separate-libraries/roles-reverse-grade.json)
preserved each outcome, including the three whole files. No behavior
was tested. A location rarely recovered a miss. In this setting
Ocelot was conservative. Ordinary string replacement produced more
exact edits and also forty different edits.

## Repeat the comparison

Use the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises)
and local bare histories in `$libraries` with the names from the pin
file. The role selector creates a private `words.json` needed to run
the lessons. Keep it local. The published reports use `parameters-`
and `roles-` prefixes.

```bash
study=evaluation.repository_coding.transfer
pins=evaluation/reports/ocelot_native_20261229/separate-libraries/pins.json
scratch=$(mktemp -d)
fn="$scratch/selection.json"
roles="$scratch/roles"
python -m "$study.keyword_libraries" "$libraries" "$fn" --pins "$pins"
python -m "$study.role_history" "$libraries" "$roles" --libraries --pins "$pins"
python -m "$study.keyword_history" "$libraries" "$fn" "$scratch/direct.json" \
  --expanded --record-refusals
python -m "$study.keyword_history" "$libraries" "$fn" "$scratch/factories.json" \
  --expanded --factories --record-refusals
python -m "$study.role_history" "$libraries" "$roles" --run named --auto --named
python -m "$study.role_history" "$libraries" "$roles" --run reverse --auto --named --reverse
for arm in direct factories; do
  python -m "$study.keyword_history" "$libraries" "$fn" "$scratch/$arm.json" "$scratch/$arm-grade.json"
done
for arm in named reverse; do
  python -m "$study.role_history" "$libraries" "$roles" --grade "$arm"
done
```
