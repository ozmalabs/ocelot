# Can a learned field edit transfer across projects?

30 December 2026. Freeze graph and adapters at `1bcc96a1`. The
[first two-word exercise](ocelot-locating-words.md) used one
inspected file and two deliberately damaged helpers. Try other
modules and keep the original tests unchanged.

[MuBench](https://2024.issta.org/details/issta-2024-papers/36/Benchmarking-Automated-Program-Repair-An-Extensive-Study-on-Both-Real-World-and-Arti)
compares artificial faults with real repairs.
[Mutation-guided diagnosis of regression suites](https://arxiv.org/abs/2604.01518)
uses program variants to probe the checks themselves. For this
experiment we can tell whether the tests detected the mistake,
then whether a proposed repair actually restored the code. Neither
measure tells us how often Ocelot completes an independent ticket.

## Before scoring

Select one production module with a small focused suite per sibling.
The choices reflect suite names, imports and aggregate counts of
indexed and attribute reads. The instructor has already seen work in
these projects. Freeze the sample before measuring the mutations or
using the learner on them.

| Project | Revision | Module | Test |
| --- | --- | --- | --- |
| ozma | `da1aafca` | `controller/display_ir.py` | `test_display_ir.py` |
| ozmaos | `79a23f6c` | `scripts/validate-build-family-matrix.py` | `test_validate_build_family_matrix.py` |
| ozma-sdk | `f2a1d561` | `python/ozma_sdk/ozmapack_layout_comparison.py` | `test_ozmapack_layout_comparison.py` |
| ozmastudio | `ad76155c` | `tools/endurance_report.py` | `test_endurance_report.py` |
| ozagia | `1b954697` | `src/ozagia/eval/compare.py` | `test_eval_compare.py` |

```mermaid
flowchart LR
 A[Five modules] --> B[Freeze up to four single mistakes per module]
 B --> C[Restore the lesson in a fresh session]
 C --> D[Supply the file, receiver, operation and tests]
 D --> E[Ask for both field names]
 C --> F[Repeat with the incorrect name provided]
 C --> G[Repeat the two gaps on the correct file]
 E --> H[Record first responses and costs]
 F --> H
 G --> H
 H --> I[Compare with the original bytes and tests]
```

* Take simple Python reads `obj["key"]` and `obj.field` with a named
  receiver, a plain identifier and single-line spelling. Exclude
  calls through the read, writes and dunder names. Require two to
  five distinct names on the receiver with that kind of access.
  The correct name must be used at least twice. Substitute a
  different name seen there. Leave a correct use for the learner.
* Order possible mistakes by the SHA-256 of the commit, path, source
  line, byte column and substitute spelling, separated by spaces.
  Keep the first per kind, receiver and original word. Take the
  first four per module. Retain all of these, including undetected
  mistakes, unsupported examples and refusals.
* Teach the two forms on unrelated tiny examples with `--unit auto`.
  Use the same saved lessons across projects. Supply the complete
  module, name of the object, taught phrase and project test file.
  Withhold addresses and correct names. Record the words, selected
  lines, original outcomes, proposed digest, actual suite runs and
  whether there is any patch. No manual corrections or weak-test
  exclusions. Repeat independently with the incorrect word supplied.
* Run only inspected project code in disposable copies. Permit the
  original file and ordinary single and paired field substitutions
  on the supplied receiver. Count any attempt to go outside those
  limits as a refusal. Cap each request at 256 test runs. Preserve
  timeouts and errors. A changed file must equal the original bytes
  to earn credit. Check for a second edit on the original as a
  separate control. Do not alter the learner in response to results
  until the entire first set has been saved.
