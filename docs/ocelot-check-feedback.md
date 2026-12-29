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
