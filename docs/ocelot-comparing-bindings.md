# Which object belongs in the instruction?

31 December 2026. The [three-word comparison](ocelot-locating-the-object.md)
found no repairs in 18 deliberately altered Python files. The tests
detected ten errors. In every detected case several objects were
plausible. Naming the object let the graph restore eight files.
[Comparing whole lessons](ocelot-locating-files.md) cannot supply a
missing word that occurs only in the output of a demonstration.

## Plan before changing how Ocelot chooses

Start at `d2f7a845`. Give Ocelot one demonstrated instruction such as
`read ? ? as ?` or `choose ? over ? on ?`, a file, coverage from trusted
tests and an explicit budget. One of those words should appear on both
sides of the edit. Learn which one from the examples.

```mermaid
flowchart LR
 A[Find pairs reached by all failures] --> B[Read candidate words within each object]
 B --> C[Form directions for every object with an alternative]
 C --> D{Can the whole comparison fit?}
 D -->|No| E[Explain the missing evidence or budget]
 D -->|Yes| F[Check all directions and then reverse the order]
 F --> G[Verify the source, object, words and positions again]
 G --> H{One consistent passing change?}
 H -->|Yes| I[Show the preview]
 H -->|No| E
```

* Require `--compare-bindings` to try more than one value of the
  shared word. Preserve the earlier question when the option is absent.
  Stay within the eight displayed choices, five words per choice and
  256 suite runs per instruction. Refuse an oversized set before
  testing any edit. An object with no other eligible spelling supplies
  no direction. Report this separately from a failed test.
* Share just the two measurements of the starting version. Check
  every proposed direction twice and bind evidence to the entire
  phrase. Never borrow a result from another object with the same
  field names. Withhold a patch if an alternative remains unresolved.
* Test ambiguity, incomplete comparisons, exact cost, misleading
  visits, a changed lesson, changed measurements, a restart and a
  different role for the shared word. Also try a non-field operation.
* Repeat the 18 exposed exercises and 13 unchanged controls with the
  same demonstrations, context restriction and budget. The old
  observer allowed edits to just one object. For this experiment
  permit one or two matching reads of any one object in that module,
  using a spelling observed on that same object. Give the graph no
  answer or object name. Keep every outcome, including refusals and
  undetected mistakes. Compare costs as well as exact recoveries.

## Results

At `ae754d76` the graph [recovered four files](../evaluation/reports/ocelot_native_20261229/field-transfer/bindings)
exactly, up from zero with the same three blanks and one allowed
object. All four were among the eight recovered when the teacher
[named the object](ocelot-words-in-context.md#results). Each
measurement below runs the corresponding file of tests. A refusal
can be cheap because the graph checks the size of the comparison
before testing any edit.

| Repository | Altered | Detected by tests | Restored | Suite runs on altered files |
|---|---:|---:|---:|---:|
| Ozma | 4 | 1 | 0 | 8 |
| OzmaOS | 3 | 2 | 2 | 246 |
| SDK | 4 | 3 | 2 | 444 |
| Studio | 3 | 3 | 0 | 6 |
| Ozagia | 4 | 1 | 0 | 8 |
| Total | 18 | 10 | 4 | 712 |

Eight alterations still passed the tests. All 13 clean controls
stayed untouched in 26 more runs. No incorrect patch was returned.
In five detected cases one object had too many candidate words,
even when others looked manageable. In the sixth there were more
than eight objects. These refusals preserve the alternatives. A
shorter list chosen in advance could hide a second passing change.

The original comparison used 36 runs. Just one SDK recovery here
cost 220. These are the same exposed, deliberately altered files.
The teacher still provides the demonstrations, operation, module,
context restriction, trusted suite and budget. An unchanged test
result doesn't demonstrate that a change is correct.

## Try the comparison

In the [restart test](../tests/test_practice_completion_migrated.py)
two objects share the same field names. The graph needs ten checks
for a unique preview. With permission for nine, it stops after
the two measurements of the original. The call example uses the
same rules with a different position for the shared word.

```bash
python -m pytest -q tests/test_practice_completion_migrated.py \
    -k 'compare_bindings or three_gaps_in_an_instruction'
```

[Prepare the project copies](ocelot-field-transfer.md#repeat-a-run)
at `ae754d76`. Repeat with the same teacher and a fresh output folder.

```bash
python -m evaluation.repository_coding.field_transfer "$siblings" "$out/bindings" \
    --check --vary-quotes --trial-budget 256 --same-context --omit-receiver --compare-bindings
```

The [traceback experiment](ocelot-traceback-evidence.md)
asks how much of the cost and ambiguity can be removed with
evidence already available when a test fails.
