# A changing field with an intact middle

30 December 2026. Start at `5b7d740d`. During the first
[scope study](ocelot-scope-question.md) we found a different cause
of withholding. A field moved by a rule can be copied unchanged.
A field changed at both ends may still contain an intact value.
The graph already uses [text boundaries](ocelot-syntax-units.md#after-inspection)
after a teacher supplies the unit. Can it apply the same check
when deciding what unit to learn?

## Plan and controls

```mermaid
flowchart LR
 A[Keep views with direct bindings] --> B[When none survive, test an internal capture]
 B --> C[Check the same named column on every observation]
 C --> D[Learn the two boundaries and test every pair]
 D --> E[Rank only the views that explain the examples]
 E --> F[Teach and verify using the normal rules]
 F --> G[Check another observation after restart]
 G --> H[Recheck every first proposal and saved question]
```

1. Reuse the existing graph terms. Keep the field bounds, shape
   checks, exact replay, exceptions and repeat prevention. Do not
   infer a missing value from the test result or an off-graph search.
2. Test nested expressions, a record outside coding, conflicting
   examples, two fields changing together and an already changed
   result. Verify the effect of removing the rule. Compare with
   the same examples and an explicit syntax unit.
3. Recheck all 135 files with automatic selection. Compare the
   actual patch text and every scope question with the preceding
   result before answering. Count any lost success, extra change
   or changed control. The larger [Ozma example](ocelot-syntax-units.md#after-inspection)
   is known from development. Continue to report all six unfinished
   historical files and all nine historical controls.
4. Check a new family of examples after freezing the graph.
   The fact that an edit preserves the observed text proves
   neither that it implements a requirement nor that a function
   call is safe to repeat.

## What the graph learned

At `95ff96c3` the [choice of view](../scripts/practice_structure.py)
uses the [same terms](../scripts/gen_binding_transfer_seed.py)
as a lesson with a supplied unit. A complete explanation by whole
fields still takes precedence. Otherwise one varying named field
can change at its boundaries, provided the graph can recover a
nonempty interior and reconstruct **all** demonstrations exactly.
The [original limits](ocelot-syntax-units.md#after-inspection) apply.
Conflicting views of a changed field still require help.

### A missed exception

Freeze the graph and teach two records. In each, recode the
second item in `["route", "in:K/stop"]` to `"out[K]"`. Vary
the letter. Save and reload the agent in a new session. Try
`ΣΣ`, an already recoded record, a different ending and a record
labelled `other`. Compare whole outputs and repeat the edit.

At `e99ecf72` the JavaScript and Rust examples passed.
**Python also changed the record labelled `other`.** The parser
exposed matching quotes on both sides of the text as named values.
That made the smaller view look as though it had a label. Two
identical boundaries around a value outside coding reproduced
the problem.

At `203ead90` the graph requires a stable named value on one
side of the changed field that does not also occur on the other.
The rule knows neither the grammar nor the delimiter. All three
[language examples and the separate record checks](../tests/test_practice_structure_migrated.py)
passed. A label repeated on both sides can now cost a real
match. A distinct label still cannot establish intent.

## Repeat on the same files

Follow the [scope comparison](ocelot-scope-question.md#reproduce-the-study)
with the new graph. All 135 raw first responses at `95ff96c3` and
`203ead90` were byte identical. The new tests were needed to
expose the excess change.

Compared with `6ebc5791`, the [first proposals](../evaluation/reports/ocelot_native_20261229/frame-auto.json)
changed in three historical files. Two moved from no explanation
to two competing views and withheld the patch. The third recovered
the missing argument and line wrapping for the last call in Ozma
`bd18eac6`. It kept an unseen numeric value inside the call. That
file was known during development.

| Selection | Complete | Partial | Withheld | Wrong | Exact sites | Controls changed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Recorded, automatic | 1 | 0 | 5 | 0 | 1/10 | 0/9 |
| Constructed, automatic | 27 | 7 | 26 | 0 | 136/331 | 0/60 |
| Constructed, ten answers | 33 | 11 | 16 | 0 | 214/331 | 0/60 |
| Constructed, ten opposite answers | 27 | 12 | 18 | 3 | 157/331 | 0/60 |

All 120 constructed responses were unchanged, including the
questions. This also held for each of the [two answer runs](../evaluation/reports/ocelot_native_20261229/frame-answers.json).
No historical file had a scope question. We have only one example
of recovering an actual historical file this way. The graph did
not discover which argument the project needed or check its effect.

The [next study](ocelot-agree-on-scope.md) revisits the cases
where the same evidence supports two scopes.
