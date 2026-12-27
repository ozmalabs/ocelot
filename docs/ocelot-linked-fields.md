# A clarification for related fields

27 December 2026. Start at `17648f1e`. The third [inspected OzmaOS
request](ocelot-sibling-repairs.md#development-results-on-report-fields)
requires several related changes in a validator. A single record shows
the current values. Replacing constants with those numbers would leave
the same problem on the next update.

## What to learn from existing work

[Auto-Join](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/12/autojoin-fullversion.pdf)
uses row pairs to infer transformations that relate data from different
tables. Here the examples will serve as a check on a proposed link
between two fields. Require multiple distinct pairs and repeated uses
of each pair. Preserve existing identity and type checks.

[Ask or Assume?](https://arxiv.org/abs/2603.26233) studies how agents handle
missing requirements in repository tasks. [ClarifySDK](https://arxiv.org/abs/2612.04314)
tests whether questions elicit the information needed to finish a task.
Use the distinction between identifying a gap and solving the original
problem. Measure the first request, the information supplied on the
second and the proposal's behavior on values the editor never saw.

## Plan and acceptance

```mermaid
flowchart TD
 A[Freeze the current miss and inputs] --> B[Find a repeated relationship in the failed validator]
 B --> C[Check against at least two example pairs]
 C --> D[Ask which values the contract permits]
 D --> E[Reopen the same sources and tests with a short answer]
 E --> F[Read and check both inputs and update every linked use]
 F --> G[Reconstruct the edit and require two full passes]
 G --> H[Verify after restart with changed and inconsistent reports]
 H --> I[Replay the earlier single-field cases]
```

* Retain the original [first answers](../evaluation/reports/ocelot_transfer_20261227/history/first.json)
  and the subsequent [record experiment](../evaluation/reports/ocelot_transfer_20261227/history/records.json).
  Treat this as development. The target patch and upstream tests are known.
* Keep the subject, all 246 original files, the same named test file
  and 32-trial limit. Allow one clarification naming the link and its
  positive-integer constraint. Supply no Python code, new variable names,
  line numbers or target file. Keep the test source separate.
* Require an executed rejection, a unique binding in a conjunction,
  pre-existing local checks of both identities and a complete example
  with consistent values. Require one atomic edit and refuse ambiguous
  pairs, name conflicts, changed evidence and incomplete coverage.
* Verify every changed byte and all 58 upstream checks after restart.
  Try different positive values, equal values, invalid types,
  missing values and disagreement at each destination. Exercise
  differently named records in the regression suite.
* A human authored the clarification and extra checks after reading
  the change. Measure any reduction in instruction size separately
  from success on unseen tasks or a developer's time saving.

## Result

The [measurement](../evaluation/reports/ocelot_transfer_20261227/history/links.json)
at `66e24f1a` used the commit subject and one trusted file. Six failing
traces reached the first expected row and the rejection. No trace
established what to do at all six destinations. The source and
example together showed which input accompanied each identity.
Ocelot asked whether to carry those values to all six records and
whether each had to be a positive integer. It spent no candidate trial
until it received the 54-byte [answer below](#repeat-the-example).

The proposed file matched the historical production file byte for byte
after applying the diff. All 58 tests passed on the candidate, on
confirmation and after a restart. The proposal fixed 34 failures and
preserved 24 passes. The [replay](../evaluation/repository_coding/transfer/linked_checks.py)
then ran 31 additional methods against the original and the change.
They used the upstream report builder. None went to the editor.

| Extra checks | Methods | Fixed | Preserved |
| --- | ---: | ---: | ---: |
| Positive values including equal, reversed and boundary cases | 7 | 6 | 1 |
| Wrong value at just one destination | 6 | 0 | 6 |
| Changed input with all destinations still at one | 2 | 2 | 0 |
| Missing input with all destinations still at one | 2 | 2 | 0 |
| Invalid values throughout one group, including zero and Booleans | 14 | 0 | 14 |

The two earlier string repairs still matched. The third unassisted
record attempt still withheld the change, now with a specific question.
One validator and a synthetic order-count example exercise this rule.
Its effect on independent tasks and on developer effort remains unknown.

## Repeat the example

Use Bash from Ocelot with the [coding prerequisites](ocelot-coding-ability.md)
and trusted local OzmaOS history. Run these blocks in the same shell.
The first command expects a request for clarification with exit code 2.
It saves only a private session and an answer outside the repository.

```bash
set -eu
work=$(mktemp -d)
repo=../ozmaos
tests=66e24f1a1ea1615286373a99a745baf636a71467
suite=scripts/test_validate_windows_service_scm_report.py
common=(--root "$repo" --python-root scripts --tests-at "$tests")
repair=(--revision "$(git -C "$repo" rev-parse "$tests^")"
        --repair --repair-suite "$suite" --repair-records --json)
status=0
python -m scripts.ocelot_code "${common[@]}" "${repair[@]}" \
  --ticket "$(git -C "$repo" log -1 --format=%s "$tests")" \
  --save-session "$work/asked" >"$work/first.json" || status=$?
test "$status" -eq 2
python -c 'import json,sys; print(json.load(open(sys.argv[1]))["reason"])' "$work/first.json"
```

If the stated rule is correct, supply the sentence printed by the
question. This example uses the exact supported wording. A bare
`yes` gives no rule. A different source corpus, changed test files,
framework or import root requires a new request.

```bash
request_id() {
  python -c 'import json,sys; print(json.load(open(sys.argv[1]))["request_id"])' "$1"
}
python -m scripts.ocelot_code "${common[@]}" "${repair[@]}" \
  --load-session "$work/asked" --clarify "$(request_id "$work/first.json")" \
  --detail 'Require a positive integer item_revision per entry_id.' \
  --explain --save-session "$work/proposed" >"$work/proposal.json"
python -c 'import json,sys; print(json.load(open(sys.argv[1]))["patch"])' "$work/proposal.json"
```

Inspect the two reads, four conditions and six uses before verifying
the saved result. All three commands leave the working tree unchanged.

```bash
python -m scripts.ocelot_code "${common[@]}" \
  --load-session "$work/proposed" --record-checks "$(request_id "$work/proposal.json")" \
  --proposal-json "$work/proposal.json" --verify-suite "$suite" \
  --save-session "$work/reviewed" >"$work/verification.json"
python - "$work/verification.json" <<'PY'
import json, sys
report = json.load(open(sys.argv[1]))
print(report["status"], len(report["fixed"]), "fixed", report["preserved"], "preserved")
PY
```

## Supported relationship

The [native rule](../runners/coding/src/repair/records/linked.rs)
handles a conjunction assigned to a local, immediately followed by
a rejection if that local is false. It looks for two to four consecutive
identity reads from the same parameter and checks of their exact
integer values. Four to sixteen row comparisons must share one
integer field and the same original constant. Their calls take an
actual row or page, an expected dictionary and a tuple of integer keys.
Each identity must occur twice or more.

For example, `order_west_id` in an expected `order_id` slot and a
constant `unit_count` suggest `order_west_count`. Check that name on
the parent record, the value in the corresponding direct or single-item
nested row, and the other literal anchors. Require distinct positive
example values across identities to disambiguate the link. The proposed
code also accepts equal positive values. A conflicting record, an
existing local with the proposed name or a failed trace that continued
to a later comparison stops the operation.

The submitted question and a proof for the eventual edit are separate
native graph nodes. The proof links each input to the original lines
that use it. Reconstruction, trial, confirmation and verification
all operate on the same original sources. No individual partial edit
can be released.
