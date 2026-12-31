# One caller, two different lessons

31 December 2026. Start at `49e4785a`.
[Following a failure](ocelot-following-a-failure.md) can apply one
instruction at two linked sites. The [validated option](ocelot-validating-a-new-option.md)
needed two different instructions. Can the observed rejection of
one word link two learned actions? Keep the distinction between
[locating and verifying an edit](ocelot-coding-research.md#what-the-native-graph-transferred).

## Experiment

```mermaid
flowchart TD
 A[Demonstrate two distinct instructions] --> B[Restart with one failing caller]
 B --> C[Try each eligible operation at the caller]
 C --> D[Repeat one unsuccessful edit]
 D --> E[Verify the actual next rejection and the predicted receiver]
 E --> F[Keep the first proposal at its original address]
 F --> G[Compare independently taught uses of the same word at the receiver]
 G --> H[Repeat both singles and the combination on the original]
 H --> I[Recheck the first measurements and the two bindings]
 I --> J[Report both instructions with the addresses]
```

Give no source positions, operation names, instruction words or receiver
name on the request. Supply one file, trusted checks and a budget of
16 measurements as in the Ozagia exercise. Keep the ordinary comparison
separate. No inferred step can depend on the current answer bytes.

* Use unrelated names, both declaration orders and different positions
  for the argument word in the two instructions. Keep a similar
  unvisited receiver. Reject a missing lesson, mismatched call,
  alternative target, missing budget, unstable result or mutation
  of the earlier proof. Both singles have to fail. A successful
  single ends the search.
* Preserve each earlier observation. A second operation can supply
  the receiver only on evidence of the same rejection after a
  demonstrated change. Keep the ability to use the same lesson twice.
* Supply the helper in the SDK and exercise one caller directly. Try
  the upstream suite separately. It has two calls through `**limits`
  with no recorded argument names. Missing evidence must never
  nominate a location. A later experiment can ask how to describe
  what the runtime observed there. Keep all seven checks.

## Mixed operations

Five of nine new cases failed at `47f7721c`. At `04e8bd25`
[the carried region](../scripts/practice_reached.py) retains
the exact original instructions, proposals and source windows.
[The comparison](../scripts/practice_dependencies.py) rechecks
the earlier attempt. Both declaration orders inferred `send receipt`
at the caller and `receipt as filler` at the function using a list.
The nearby similar definition stayed unchanged. All 52 dependency
checks passed, including the new CLI exercise with actual calls.
In the JSON the receiver supplies `instruction` for a mixed request.
Read `completion.location.members` or use `--explain` to see
the individual instructions and locations.

### SDK comparison

The [initial report](../evaluation/reports/ocelot_native_20261229/introduce-parameter/caller-initial.json)
used the four external demonstrations, helper and other modules from
the [previous exercise](ocelot-validating-a-new-option.md#results).
The missing functions in the dependency module came from its parent.
Use the same budget of 16 for inference. The directed pair is a
separate six-run comparison. All initial responses below come from
`66b2a56c`. Both teaching orders and the short examples gave
byte-identical reports.

| Visible to the graph | Request | Runs | Result |
|---|---|---:|---|
| Default pin limit and new owner limits | Follow | 6 | Withheld. The first edit broke the default check |
| Package identity and new owner limits | Ordinary inference | 6 | No single change passed |
| Package identity and new owner limits | Follow | 16 | Both edits selected |
| All seven upstream tests | Follow | 2 | No common rejection |
| All seven upstream tests | Both instructions given | 6 | Both edits selected |

The first set included an old caller that would also start passing
the new keyword to a yet unmodified receiver. The second set used
an earlier return through the package identity check. Its passing
method never entered the receiver. Changing the control is a material
difference. Both failing subtests exercised the outer function.
Only the second set let the graph trace the remaining failure.

Both previews matched the complete revised module. **All seven
upstream checks and all four boundary checks passed** separately
on both outputs, including the original default. For the inferred
preview the seven upstream tests were kept out of selection. They
had already been inspected earlier in development.

## Next test with all callers

The runtime can report the exact function object for a call that
uses `**limits`, even without revealing the argument names. Test this
in the existing opt-in `--follow-keyword` comparison. Require at least
one full observation naming the rejected keyword. Every incomplete
observation must be a type error on entry to the very same function
with matching declaration and signature. It cannot supply a name,
identify a different site, or substitute for a missing observation.

Preserve the strict ordinary and joint comparisons. Test an altered
target, signature, error type, mixed keywords, missing names in
every reading, changed evidence and a remaining failed check.
Repeat the complete five conditions, keeping the two-run refusal
above as the original result.

## Result with all seven checks

**Ocelot proposed both changes and reproduced the whole dependency
module.** The [repeat](../evaluation/reports/ocelot_native_20261229/introduce-parameter/caller-replay.json)
at `a0495a14` detected `owner_limit` at `_large_inventory`. Five
failed methods supplied the keyword. Two supplied the same function
without the names of the arguments. Their IDs appear in
`results.upstream.record.first.unpacked`. In the changed version
the same tests rejected the same word at `_dependencies`.

| Stage | Runs | Failed tests |
|---|---:|---|
| Original and first comparison | 6 | 7 in every run |
| Observe the revised caller | 2 | 7 both times |
| Original, either edit and both together | 4 | 7, 7, 7, 0 |
| Repeat the whole comparison | 4 | 7, 7, 7, 0 |

The first inferred instruction was `limit owner_limit`. The second
was `bound owner_limit`. The four boundary checks also passed on the
combined module. All five conditions were repeated in both teaching
orders and with shorter demonstrations. The three reports were
byte-identical. The refusal on the default caller remained.

The [guest](../scripts/ocelot_keyword_calls.py) records function
metadata for `CALL_FUNCTION_EX` and leaves the variables and values
alone. Of 23 focused cases, 15 failed at first. Five still failed
with only the new observations. All passed with the
[agreement rule](../scripts/practice_keywords.py). The keyword and
dependency suites passed all 139 tests including the CLI explanation.

### Repeat these comparisons

Use the trusted [history environment](ocelot-native-learning.md#environment-for-the-history-exercises).
The [driver](../evaluation/repository_coding/transfer/option_caller.py)
uses the SDK revision above.

```bash
study=evaluation.repository_coding.transfer
out=$(mktemp -d)
python -m "$study.option_caller" ../ozma-sdk "$out/result.json"
python -m "$study.option_caller" ../ozma-sdk "$out/reverse.json" --reverse
python -m "$study.option_caller" ../ozma-sdk "$out/equal.json" --equal
cmp "$out/result.json" "$out/reverse.json"
cmp "$out/result.json" "$out/equal.json"
```

## An existing caller can also reach the second rejection

At `d4d9f346` the two versions of the direct comparison still
differ. A test of the default limit passed before forwarding,
because the parent caller omitted the keyword. The proposed caller
also forwards its default, so the same receiver rejects it.
That first version would regress an existing caller and must never
be released. It is also the only version that can reveal this
second rejection.

```mermaid
flowchart TD
 A[One forwarding attempt failed twice] --> B[Verify every original failure remains]
 B --> C[Retain the exact set of failures of the changed version]
 C --> D[Trace the same changed version twice]
 D --> E[Every failure must identify the predicted receiver]
 E --> F[Require each newly failed method to name the same keyword]
 F --> G[Recheck each single edit on the original]
 G --> H[Require the full changed failure set when repeating the caller alone]
 H --> I[Require all checks to pass twice on the pair]
```

Keep the same budget, same source and identical tests. Require full
keyword evidence if a new failure appeared. A different reason for
a failure, one successful version changing the diagnosis, an
unexplained failure and a missing, changed or extra test ID all
block the joint attempt. Preserve the strict ordinary comparison.
Repeat the legacy condition and both versions of the seven upstream
checks. Inspect the matching module and all boundary outcomes.

## Default caller result

[At `cb5c53f9`](../evaluation/reports/ocelot_native_20261229/introduce-parameter/caller-default.json)
the legacy comparison recovered the same dependency module in 16
suite runs. In each pass through the four versions the observed
failure counts were 1, 2, 1 and 0. The changed caller broke the old
check in exactly the same way both times. The added rejection
named the expected receiver and parameter. Both passing versions
were the pair. All four boundary checks and all seven SDK tests
also passed separately. The ordinary unassisted single comparison
still stopped after six runs.

This took the same teaching as before. Both orderings and the
shorter examples again gave identical reports. Twelve of the
thirteen new controls failed before the rule changed. All passed
afterwards. The result carries `lesson_comparison.intermediate_failures`,
including the previously passing test when applicable. The checks
and failure names remain part of the evidence through both trials.

To try the larger SDK exercise with ordinary CLI flags, see
[test one file inside a package](ocelot-coding-ability.md#test-one-file-inside-a-package).
The [isolated runtime exercise](../evaluation/repository_coding/check_runtime.sh)
also teaches two operations from separate Git changes, restores the
session and applies them in a package. Its visible checkout omits
the evaluation code, both offline rule generators and the repository
editor. The package contributes fixed imports to the tests.
