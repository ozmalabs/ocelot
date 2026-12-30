# Can Ocelot find the file from failures?

31 December 2026. [Comparing lessons](ocelot-comparing-lessons.md)
still needed the instructor to identify the file. Given a small
package, can the graph find a single supported change across the
package? Use the same eight examples. Freeze the suite variants and
the demonstrations before testing. This remains an inspected case.

## Plan

```mermaid
flowchart LR
 A[Load the saved lessons] --> B[Reserve tests for every eligible lesson]
 B --> C[Observe all files twice]
 C --> D[Find the paths visited by every failure]
 D --> E[Read the relevant regions of those files]
 E --> F[Check a region against all failures by path and line]
 F --> G[Compare versions of the full package]
 G --> H[Withhold ambiguity or show one verified patch]
```

* Let `--compare-lessons` accept repeated paths or a tracked Python
  glob. Keep the 4 MiB limit. Bound this mode at 32 files so 128
  tests fit the existing 4096 coverage records. Never drop a matching
  file to fit. Leave earlier trial limits in place.
* Ask the graph which files need a syntax reading after two identical
  measurements. A row in another file at the same line number cannot
  substitute for a visit. Preserve the complete input set and verify
  all digests, the suite and the inventory through every trial. Check
  that the rendered version matches the version actually tested.
* Test disjoint failing paths, multiple visited files, identical line
  numbers, missing and changed measurements, reordered files and
  altered versions of a file outside the suggested edit. Remove the
  file selection rule. Check that the adapter cannot choose a file.
* Repeat the Ozma exercise on **all** Python files in the parent
  `agent/multiseat` package. Supply no diff, file label, operation,
  line or arguments. Check what the original and augmented suites
  decide. Compare the result with the earlier replay and run a test
  withheld from selection. Record the amount of instructor help and
  any refusals. Keep the scope to one edit at a time.
