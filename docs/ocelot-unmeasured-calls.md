# Which calls did the suite miss?

30 December 2026. Start at `d2683ab4`.

All six [omitted caller examples](ocelot-checked-sequences.md#what-weak-evidence-misses)
passed the supplied checks but changed what `partner()` returned.
The graph can [remember the failure](ocelot-sequence-review.md)
once someone provides the missing check. Can it ask about the
specific untested use before anyone tells it that it mattered?

## Plan

```mermaid
flowchart TD
 A[Observe the existing run on the parent file] --> B[Keep measured lines tied to the suite and source]
 C[Finish a checked proposal] --> D[Read declarations and direct calls in both versions]
 B --> E[Graph compares these facts with the receipt]
 D --> E
 E --> F[Find changed definitions with unchanged callers]
 F --> G[Identify call lines missing from the parent observations]
 G --> H[Ask which outcomes the caller should keep]
 H --> I[Teacher can add checks or challenge the preview]
```

* Use the existing named Python tests. Do not run new code or
  create tests on the user's behalf. The question is advisory.
  A caller might be *meant* to see the new value. No rule may
  classify the patch as wrong just because it found such a call.
* Compare source facts and test evidence in the graph. Limit this
  first reading to a direct use of a uniquely named top-level
  function by another unchanged function in the same file.
  Keep the question specific to the source path, checked patch
  and suite. Distinguish absence of line observations from a test
  that actually asserts the right behaviour.
* Try a single change and a sequence. Test uncalled functions,
  called functions, a skipped branch in an otherwise exercised
  caller, local shadowing, method calls, duplicate declarations,
  a suite that executes a call but ignores its value, a changed
  receipt, a missing graph rule and reload.
* Repeat the six cases with the omitted obligation, with a
  requirement to preserve the old value and with a requirement
  to accept the new value. Measure questions and actual outcomes
  separately. Preserve the unassisted proposals for comparison.

## Results

[24 trials](../evaluation/reports/ocelot_native_20261229/unmeasured-calls.json)
at `a66ca88c` used the same six layouts and two price changes.
The old and new requirements on the partner contradict each
other. We ran each independently against every proposed file.

| Extra evidence supplied | Previews | Questions | Preserved old price | Accepted new price |
| --- | ---: | ---: | ---: | ---: |
| No call to `partner()` | 6 | 6 | 0 | 6 |
| Call and ignore the result | 6 | 0 | 0 | 6 |
| Assert the old price | 0 | 0 | No proposals | No proposals |
| Assert the new price | 6 | 0 | 0 | 6 |

**Every omitted case got the right question, and the same
potentially wrong proposal.** All six changes matched the earlier
bytes. The missing information is whether the partner should keep
the old price. The question asks the reviewer to supply that
information. Merely observing the call does not expose the
requirement. All six trials that ignored its return value missed
this risk.

When the reviewer did want to keep the partner price, a [joint
experiment](ocelot-joint-edits.md#results) found a solution by
adding a lesson about redirecting calls and changing the task
to deal with those two instructions together.

The first measurement found no line records for *any* single-line
function on system Python 3.14.10. The [monitoring API](https://docs.python.org/3.14/library/sys.monitoring.html)
separates function entry from line transitions. The disposable
[unittest guest](../scripts/ocelot_suite.py) now uses function
entry to record code confined to a single line and retains
ordinary line events. The [observer comparison](../tests/test_repository_suite.py)
checks both function layouts against individually named methods.
Changing this observer changes the suite digest. Earlier reports
retain their original measurements.

## Use the question

Run the [price example](ocelot-checked-sequences.md#try-two-instructions)
with `def partner(): return rush()` added to the input.
The existing `--test-edits` path includes call evidence on both
single and combined previews. With `--explain` look for the call
line in the original file. In JSON, `call_review.sites` gives the
caller, target name, original line and one-based byte column.
Make the intended behaviour explicit in a test, then ask for a
new preview. You can also [record a failed review](ocelot-sequence-review.md)
against the original patch.

The [adapter](../domains/practice_callers.py) reads definitions,
call sites, compiler bindings and the parent observations. The
[rule](../scripts/practice_callers.py) compares definition bytes
and the suite record with the preview receipt. It asks only about
unchanged, uniquely named ordinary functions calling a changed
function by name. No additional program runs are needed. This
reading does not resolve imports, rebinding, dynamic dispatch,
aliases, nested scopes or methods. Two expressions on one line
can share an observation even if only one actually ran. It can
also flag cosmetic changes. Treat a question as a reason to
check the intended behaviour. A silent review offers no assurance.

To repeat, use the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises)
and Bubblewrap. The [caller tests](../tests/test_practice_callers_migrated.py)
cover a branch inside an exercised function, repeated names,
reload, stale evidence, removal of the rule and CLI output.

```bash
work="$(mktemp -d)"
python -m evaluation.repository_coding.unmeasured_calls "$work/callers.json"
```

## Was the line seen only by passing tests?

The [SDK example](ocelot-in-context.md#sdk-results) passed
even with its new assertions removed. The price example passed
when `partner()` was called and the result discarded.
[Checked coverage](https://www.st.cs.uni-saarland.de/publications/details/schuler-stvr-2013/)
examines whether code contributes to test oracles.
[Veritas](https://arxiv.org/abs/2610.33708) changes branch
outcomes and measures detection. We can first ask something
narrower using evidence already held by Ocelot.

At `333a9803` freeze the same six layouts. Keep the original four
suites. Add three cases. In one, both prices are positive and
the test checks only that sign. In another, one method ignores
the result and then fails on a different call. Finally, use two
tests, one that ignores the result and one that asserts the new
price. Check all 42 cases before and after. Preserve patches,
test counts and independent grading. No new code execution is
needed on the preview path.

For each relevant line keep the original missing-call question.
If the line ran, collect the method names. Ask a separate
question if all those methods passed both before and after.
The graph must check the source, suite and outcome identities.
Keep both kinds of advice outside selection. Test that a changed
receipt or missing confirmation cannot license the review.

### New evidence

The [baseline](../evaluation/reports/ocelot_native_20261229/covered-calls-first.json)
and [replay](../evaluation/reports/ocelot_native_20261229/covered-calls.json)
each took 312 suite runs for the 42 previews or refusals. After
removing the new advice, the digests of the observations match
for every group of six. They include the parent, proposal,
previous questions, run count and independent checks.

| Evidence about the returned price | Previews | No trace | Only passing methods |
| --- | ---: | ---: | ---: |
| Omitted | 6 | 6 | 0 |
| Ignore the return value | 6 | 0 | 6 |
| Assert that the price is positive | 6 | 0 | 6 |
| Require the old price | 0 | 0 | 0 |
| Require the new price | 6 | 0 | 0 |
| Ignore the value in a method failing on a second call | 6 | 0 | 0 |
| One method ignores it and another requires the new price | 6 | 0 | 0 |

The [rule](../scripts/practice_callers.py) reports the second
question in `call_review.passing_only`. Each entry lists the
methods that reached the line on the parent. Their pass/fail
results agree across both files. **Only the parent was traced.**
This does not show that the same path ran on the preview.
Positivity might be the whole requirement, in which case asking
again is unnecessary. All six cases where an unrelated assertion
failed in the same test escaped the question. In those cases,
the evidence attaches to a whole method and cannot isolate a
single use of the value.
