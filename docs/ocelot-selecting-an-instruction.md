# Can Ocelot supply the instruction as well as its words?

31 December 2026. At `b340fe5b` the teacher still chooses
`read ? ? as ?` or `choose ? over ? on ?` for the
[five-project exercises](ocelot-comparing-bindings.md). The
[operation comparison](ocelot-comparing-lessons.md) learns to
choose between changes to regions, but all its words must be
visible at a single site. We want one graph to consider both
kinds of lesson.

## Plan before trying it

```mermaid
flowchart LR
 A[Reload demonstrations] --> B[Read the roles of words in each lesson]
 B --> C[Order eligible instructions]
 C --> D[Observe the original twice]
 D --> E[Plan every competing instruction]
 E --> F{Do all the plans fit?}
 F -->|No| G[Explain what is missing]
 F -->|Yes| H[Test each requested direction both ways]
 H --> I[Check the measurements and lesson identities again]
 I --> J{Exactly one passing version?}
 J -->|Yes| K[Print a preview]
 J -->|No| G
```

1. Combine `--compare-lessons` and `--compare-bindings` on one
   file. Retain the earlier comparisons and the default limit on
   the scope of a package search. Recognize a displacement from
   input and output positions. One word can pass unchanged through
   the operation. Keep donors in the demonstrated context.
2. Do not split a budget between competing instructions by hand.
   Have the graph check the total before any edited version runs.
   A hard alternative with an unknown cost cannot be ignored in
   favor of an easy one. A lesson with no applicable word need
   not spend runs. Respect a request for traceback evidence.
3. Test competing operations on the same input, order changes,
   repeated words, a restart, a changed lesson, missing receipts,
   contradictory or incomplete coverage, unavailable graph rules
   and a budget one below the required total. Exercise the CLI
   on a small task with other operations in the same session.
4. Use the same two lessons for all five projects. Supply no
   operation, object, original spelling, replacement spelling or
   source address inside the file. Compare with operation-supplied
   results on the same 18 inspected alterations and 13 clean
   controls. Report cost, wrong patches and losses alongside
   recoveries. Continue to treat the test suites and one file per
   project as teacher inputs.

## What changed with no instruction

At `6170a7d1` both the graph and the test harness received no
operation, object, field name or line number. They still received
four demonstrations across two operations, one module, the trusted
tests and a budget. The observer allowed a change to either kind of
read on any object with the replacement already in use. The learner
had to find that word in the demonstrated context.

| Comparison | Exact with instruction | Exact without instruction | Suite runs per condition |
|---|---:|---:|---:|
| [Visits](../evaluation/reports/ocelot_native_20261229/field-transfer/lessons) | 4 | 4 | 712 |
| [With exception ranges](../evaluation/reports/ocelot_native_20261229/field-transfer/locations) | 3 | 3 | 202 |

Each column covers the same 18 known alterations, including eight
that passed unchanged. The recovered files and costs matched
case by case. All proposed patches were exact. Both conditions
left all 13 clean controls untouched in 26 extra runs each. With no
instruction, six of the detected mistakes had an incomplete plan
under visits alone. Ranges recovered two in Studio but still left
one with competing passing changes. The range also ruled out
three recoverable faults with downstream errors.

In each recovery only one taught operation had an applicable
direction. A better check of competition is the
[CLI example](../tests/test_practice_comparison_migrated.py)
with a missing badge. On the same line `entry.badge.flash()`,
both a guard and a substitution can prevent the exception.

| Expectation for a missing badge | First response after restart |
|---|---|
| No exception | Two answers pass. No preview. |
| No event | Guard the call on the badge. |
| Use the card | Call `entry.card.flash()`. |

The graph [checks the total cost](../scripts/practice_comparison.py)
before trying either. Ten checks cover the two alternatives. With
permission for nine it stops after two observations of the original
and reports the full cost. Changes to a previous measurement or
lesson can invalidate the conclusion. The reservation rule is
required, even with an otherwise working observer.

## Run the comparison

For a trusted Python file and a graph taught both types of change,
run the following from Ocelot. Use a file name relative to the
repository root. The command prints a preview.

```bash
python -m scripts.ocelot_code --root "$repo" --file "$module" \
    --load-session "$state" --test-edits "$tests" --compare-lessons \
    --compare-bindings --trial-budget 64 --explain
python -m pytest -q tests/test_practice_comparison_migrated.py
```

The [project exercise](ocelot-field-transfer.md#repeat-a-run)
uses a different observer for the five test environments. At
`6170a7d1`, run the first comparison below. Add `--require-frame`
and change the output directory for the second.

```bash
python -m evaluation.repository_coding.field_transfer "$siblings" "$out/lessons" \
    --check --vary-quotes --trial-budget 256 --same-context --omit-receiver \
    --compare-bindings --compare-lessons
```

[Try another library](ocelot-native-library-transfer.md) to see
what a fixed set of lessons covers on actual historical changes.
