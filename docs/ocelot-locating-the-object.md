# Can Ocelot also find the object?

31 December 2026. Start from `103afef5`. In the
[field exercises](ocelot-field-transfer.md), the instructor names
the object every time, even when the test suite points to one
expression. Try withholding that word. Still supply a single module,
trusted checks and examples of the operation. An instructor can
narrow the search again by naming the object when the evidence is
insufficient.

## Research and limits

[CT-Repair](https://arxiv.org/abs/2607.12605) connects static program
structure and execution evidence. Here a much smaller question is
possible. Does a particular pair of words in the learned roles appear
on lines reached by each failing test? This can be answered without
keeping the full execution history.

[Does Fault Localization Beat a Fresh Attempt?](https://arxiv.org/abs/2609.00854)
separates the effects of localization and trying again. That study
used language models. We cannot infer a benefit to this learner
from those results. Compare the very same tests with and without
the object supplied. Separately move the observations off the
relevant line without changing the source. A visit is evidence
of execution. It cannot prove which expression caused a failure.

## Plan before the comparison

```mermaid
flowchart TD
 A[Restore the demonstrated edit] --> B[Find one word copied unchanged at the same position]
 B --> C[Pair it with the input displaced by the edit]
 C --> D[Measure coverage twice]
 D --> E[Intersect observed pairs across failing checks]
 E --> F{How many different copied words remain?}
 F -->|None| G[Report missing or inconsistent evidence]
 F -->|Several| H[Ask the instructor to supply the word]
 F -->|One| I[Use that word in the original two-gap search]
 I --> J[Check costs and compare all eligible alternatives]
 J --> K[Review the evidence for the selected sites]
 K --> L[Grade against the unchanged file and controls]
```

* Use `read ? ? as ?` and `choose ? over ? on ?` with the very same
  demonstrations. In one case the object occurs first, in the other
  it occurs last. All three roles must follow from the saved graph.
  Unsupported requests must not run project code.
* Preserve the existing test budget. Include both coverage runs.
  Allow no extra attempt in which the grader supplies a name after
  a failure. If several objects remain, show the alternatives even
  when one has a larger vocabulary or appears more frequently.
  Do not try them one by one until a test passes.
* Test ambiguity, lost evidence, scope, the exact budget boundary,
  a name repeated on separate lines, a misleading line with
  several reads, a changed lesson and restoration after a restart.
  Check a separate example beyond field access. Recheck the existing
  one- and two-gap forms.
* Repeat the [18 exposed exercises and 13 controls](ocelot-words-in-context.md)
  using the same quote variation, context restriction and maximum
  of 256 suite runs per request. The extra omission is the only
  change to the instruction. The grader still refuses changes on
  another object. List refusals, wrong patches and total runs, and
  count an exact repair only after applying the proposed patch to a
  fresh copy. Keep the first comparison, including any regressions.

## Results

**No repair on the 18 files when all three words were missing.**
The [reports](../evaluation/reports/ocelot_native_20261229/field-transfer/unnamed)
record 36 suite runs across the altered files and another 26
across the 13 clean controls. Every detected error had several
possible objects. The other eight files passed unchanged. No
candidate patch reached the grader in this condition.

| Project | Detected errors | Candidate counts on those errors | Exact with object supplied |
| --- | ---: | --- | ---: |
| Ozma | 1 | 2 | 1 |
| OzmaOS | 2 | 3, 3 | 2 |
| SDK | 3 | 6, 4, 4 | 3 |
| Studio | 3 | 6, 5, 6 | 2 |
| Ozagia | 1 | 17 | 0 |

In Ozma the failing test reached both `ir` and `reserved`.
No increase in the trial budget can distinguish them at this step.
The correct object appeared among the displayed possibilities in
nine of ten requests. The list shows up to eight sorted names.
Inspecting the original graph observations for Ozagia put
`omissions` at position 12 of 17. The list is a prompt for the
instructor. It does not restrict the next instruction.

[Supplying the object](ocelot-words-in-context.md#results)
recovered eight files at a cost of 964 suite runs. This comparison
shows a cost of removing guidance. All these examples have been
inspected. The [driver](../evaluation/repository_coding/field_transfer.py)
only allows a change to the intended object in a temporary copy.
It would reject a trial on another object before testing it.

## Try the same operation with function arguments

In the [executable example](../tests/test_practice_completion_migrated.py)
the teacher changes `join(rows)` to `keys(rows)` and
`height(tree)` to `width(tree)`. After restart, the instruction
`route ? via ? to ?` leaves the carried argument open too.
One test reaches `min(xs)` and expects 8 for `[8, 3]`. The source
also uses `max(xs)` elsewhere. Six runs give a preview of
`max(xs)` at the intended call. Adding `sum(ys)` to the same
path leaves two arguments. Ocelot asks for word four after two
runs. Supplying `route ? via xs to ?` restores the preview.

```bash
python -m pytest -q tests/test_practice_completion_migrated.py \
    -k 'three_gaps or third_gap or same_trace or common_object or misleading_coverage'
```

The test uses `--ask-edit`, `--infer-word`, `--test-edits`,
`--trial-budget 6` and `--explain`. Only use trusted code and
tests. The general command still needs a taught operation, a
specific file and a suite. The adapter supplies readings and
runs requested checks. Removing each of `binding_find_words`,
`binding_locate_word` and `binding_check_words` separately
stopped completion. There is no fallback in this path when a
rule is missing. [Repeat the project comparison](ocelot-field-transfer.md#repeat-a-run).
