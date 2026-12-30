# Learning from a failed check

30 December 2026, Melbourne. Start at `46d8c40d`.

In the [notice experiment](ocelot-observed-transfers.md#results)
the two locations were deliberately exchanged. Ocelot produced a
well formed edit at the wrong site. The same caller still lost a
notice. A second caller gained two unwanted messages. Calling
`record_code_checks` with this preview and the observed failures
gave `ValueError: unknown coding request`. A second attempt with
the same evidence could make the same mistake.

## Plan

```mermaid
flowchart TD
 A[Propose an edit from a lesson] --> B[Read the rendered files back]
 B --> C{Has this lesson already failed on this change}
 C -->|Yes| D[Show failed checks and withhold this patch]
 C -->|No| E[Preview]
 E --> F[Test original and candidate independently]
 F --> G[Bind observations to both sets of files and one suite]
 G --> H[Compare each named check and retain the result]
 H --> C
 D --> I[Review locations or provide new evidence]
 I --> A
```

* Reuse the existing observations format. Track the source of the
  proposal through the request, lesson, selected pattern and exact
  versions of every file, including unchanged files. Check the
  original outcomes of any runs used to select a site.
* Compare the outcomes in the ordinary graph. Identify fixed,
  preserved, still failing and newly failing checks. Withhold a
  repeated change if a check still fails or regresses. A passing
  report must never teach an edit, approve a location, erase a
  failure or write a file.
* Reproduce the wrong proposal. Check the two versions and the
  reverse patch in a separate process. Repeat the request after a
  restart. Correct the locations and try again. Also test a patch
  that fixes the symptom and breaks a control. Verify that a
  different input can still benefit from the original lesson.
* Test invalid reports, disabled rules, repeated and conflicting
  results, two files and a saved CLI session. Keep the original
  test command working on earlier repository proposals.

## Result

The [Node replay](../evaluation/reports/ocelot_native_20261229/checked-transfers.json) used a single lesson and
three successive saved sessions. Each trial ran the original and
the changed program, reversed the patch and confirmed the old
behaviour. It tested both callers on HTTP 429 and 404.

| Input | Fixed | Still failing | Newly failing | Retry after restart |
| --- | --- | --- | --- | --- |
| Reversed site labels | None | Poll 429 | Legacy 404 and 429 | Withheld |
| Both sites selected by hand | Poll 429 | None | Legacy 404 and 429 | Withheld |
| Corrected labels | Poll 429 | None | None | Same preview |

A human corrected the labels. The agent learned **which exact
change conflicted with a reported outcome**. It cannot establish
that a report is true or find the correct caller from that report
alone. The second result shows why fixing the symptom is insufficient.
This is a reconstruction of the example from the review. It gives
no measure of performance on a new ticket.

The [rules](../scripts/practice_checks.py) consult previous
comparisons for the same lesson, instruction and complete set
of input and output path/digest pairs. Repeating a report reuses
its comparison ID. A later success leaves earlier counterexamples
in place. Changing a file, including an unchanged control, starts
a different comparison. The lesson and other possible locations
remain available. Keep a copy of your earlier session if the
observations themselves are uncertain.

The [profile check](../scripts/measure_ocelot_utilisation.py)
also reads two Python functions back into native terms and compares
their computed results. Disabling location, readback, comparison
or retention individually breaks that check. Run the notice exercise
with Node installed and a new output path.

```bash
python -m evaluation.repository_coding.checked_transfers /tmp/notice-results.json
```

## Record a check

Start with the [callback walkthrough](ocelot-observed-transfers.md#ask-for-an-observation).
Continue in the same shell. Save the final preview as JSON for inspection.

```bash
ocelot_trace --file app.js --ask-edit 'carry alert into notify' --observations "$work/observed.json" \
    --load-session "$work/two" --save-session "$work/preview" --json > "$work/edit.json"
request=$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' < "$work/edit.json")
```

Check the reviewed change in memory. For this
small fixture the queue must deliver the flag and the two other
callbacks must retain their defaults. Use only the known fixture
below. This example runs trusted JavaScript with Node.

```bash
python - "$repo/app.js" "$work/edit.json" > "$work/checks.json" <<'PY'
import hashlib, json, subprocess, sys
from pathlib import Path
source = Path(sys.argv[1]).read_text()
edit = json.loads(Path(sys.argv[2]).read_text())
updated = source.replace("count => notify(count)", "(count, alert) => notify(count, alert)")
driver = """
function notify(packet, flag = packet.note) { return flag }
let state = true
for (const step of [join, east, west]) {
    state = step({note: step === east ? false : state}, state)
}
console.log(JSON.stringify([state, west({note:false}, true), join({note:false}, true)]))
"""
def run(code, version):
    pin = hashlib.sha256(code.encode()).hexdigest()
    assert pin == edit[version]
    got = json.loads(subprocess.check_output(["node", "-"], input=(code + driver).encode()))
    cases = dict(queue=True, west=False, join=False)
    checks = dict(suite_sha256=hashlib.sha256((driver + json.dumps(cases)).encode()).hexdigest(),
                  sources={"app.js": pin}, passed=[], failed=[])
    for (name, want), actual in zip(cases.items(), got, strict=True):
        checks["passed" if actual is want else "failed"].append(name)
    return checks
print(json.dumps(dict(parent=run(source, "before"), candidate=run(updated, "after"))))
PY
ocelot_trace --load-session "$work/preview" --record-checks "$request" \
    --observations "$work/checks.json" --save-session "$work/tested"
```

Expect `improved` with `queue` fixed and two passes preserved.
The command stores the result. It does not execute a check or
modify the file. Use the same names and suite on both sides,
including every run used to choose a site. Include all the files
in the preview. Use a new single-lesson file preview with a patch
or [an approved companion row](ocelot-corresponding-rows.md#what-if-a-check-fails).
For a row, the ID belongs to the answer that returned the patch.
A scope question, group review across lessons, composed plan or
older session without the rendered digests cannot supply this record.
Reported regressions and remaining failures exit with code 2
and save the result. Passing checks on both versions give
`preservation_only`.
