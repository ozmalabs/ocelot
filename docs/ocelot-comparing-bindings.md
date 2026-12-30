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
